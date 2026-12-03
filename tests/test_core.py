import json
import unicodedata
import uuid
import zipfile
from pathlib import Path
import numpy as np
import pytest
from PIL import Image, ImageDraw
from docx import Document as WordDocument
from openpyxl import Workbook
from ocr_app.config import Settings
from ocr_app.errors import ConversionError
from ocr_app.ir import Document, Word, Page, Block, Cell, Table
from ocr_app.layout import group_lines, text_blocks, finalize
from ocr_app.ocr import parse_tsv
from ocr_app.tables import detect_grids, grid_block
from ocr_app.excel import selection, excel_to_ir, format_value
from ocr_app.metrics import normalize, text_metrics, table_metrics, reading_order
from ocr_app.word_builder import build_word
from ocr_app.validation import validate
from ocr_app.jobs import Jobs


def document():
    return Document("sample", str(uuid.uuid4()), {}, {})


def test_normalization_trace():
    raw = unicodedata.normalize('NFD', 'Tiếng Việt')
    word = Word(raw, [0, 0, 10, 10])
    assert word.text == 'Tiếng Việt' and word.raw_text == raw
    assert normalize(raw + '\u00a0\tABC\n') == 'Tiếng Việt ABC'


def test_metric_insertions_and_diacritics():
    assert text_metrics('a', 'aaaa')['cer']['rate'] == 3
    result = text_metrics('Tôi ở Hà Nội', 'Tôi ơ Hà Nôi')
    assert result['diacritic_substitutions'] == 2
    assert text_metrics('', 'x')['cer']['rate'] is None
    assert text_metrics('Tôi', 'tôi')['cer']['S'] == 1


def test_split_merge_reading_order():
    assert reading_order(['A B', 'C D'], ['A', 'B C D'])['missing_reference_blocks'] == 0
    assert reading_order(['Alpha beta', 'Gamma delta'], ['Gamma delta', 'Alpha beta'])['inversions'] == 1


def test_missing_table_penalized():
    ref = [{'n_rows': 2, 'n_cols': 2, 'cells': [{'row': r, 'col': c, 'text': str(r)} for r in range(2) for c in range(2)]}]
    result = table_metrics(ref, [])
    assert result['shape_accuracy'] == 0 and result['missing_cells'] == 4


def test_lines_and_paragraph_gaps():
    words = [Word('hai', [35, 0, 55, 12]), Word('Một', [0, 1, 25, 13]), Word('Ba', [0, 18, 25, 30]), Word('Bốn', [0, 100, 25, 112])]
    lines = group_lines(words)
    assert [line.text for line in lines] == ['Một hai', 'Ba', 'Bốn']
    assert len(text_blocks(words, 100)) >= 2


def test_tsv_strict_and_raw():
    header = 'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'
    words = parse_tsv(header + '5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t95\tViệt\n')
    assert words[0].bbox == [10, 20, 40, 32] and words[0].confidence == 95
    with pytest.raises(ConversionError):
        parse_tsv(header + '5\t1\tbad')


def test_grid_variable_columns():
    image = Image.new('RGB', (1000, 1200), 'white')
    draw = ImageDraw.Draw(image)
    for x in (100, 500, 650, 900):
        draw.line((x, 200, x, 600), fill='black', width=3)
    for y in (200, 300, 450, 600):
        draw.line((100, y, 900, y), fill='black', width=3)
    grids, _, _ = detect_grids(np.array(image))
    assert len(grids) == 1
    block, selected = grid_block(*grids[0], [Word('A', [120, 230, 140, 250])])
    assert block.table.n_cols == 3 and block.table.n_rows == 3
    assert len(block.table.cells) == 9 and selected == {0}


def test_word_roundtrip_with_merge_and_image(tmp_path):
    doc = document()
    table = Table(2, 2, [Cell(0, 0, [0, 0, 100, 20], 'Tên hàng', 1, 2), Cell(1, 0, [0, 20, 50, 40], 'Sách'), Cell(1, 1, [50, 20, 100, 40], '5')], [50, 50])
    Image.new('RGB', (50, 50), 'blue').save(tmp_path / 'figure.png')
    doc.pages = [finalize(Page(0, 100, 200, None, 'ocr', blocks=[Block('text', [0, 0, 100, 20], lines=group_lines([Word('Tiếng Việt', [0, 0, 100, 20])])), Block('table', [0, 30, 100, 70], table=table), Block('image', [0, 80, 50, 130], asset='figure.png')]))]
    build_word(doc, tmp_path / 'out.docx', tmp_path)
    result = WordDocument(tmp_path / 'out.docx')
    assert result.paragraphs[0].text == 'Tiếng Việt'
    assert len(result.tables) == 1 and len(result.inline_shapes) == 1
    assert result.tables[0].cell(0, 1).text == 'Tên hàng'
    doc.save(tmp_path / 'test.ir.json')
    assert json.loads((tmp_path / 'test.ir.json').read_text(encoding='utf-8'))['schema_version'] == '1.0'


def test_excel_selection_merge_and_formula(tmp_path):
    wb = Workbook(); ws = wb.active; ws.title = 'Dữ liệu'
    ws.append(['Tên', 'Giá']); ws.append(['Sách', 1200.5]); ws['B2'].number_format = '#,##0.00'
    ws.merge_cells('A3:B3'); ws['A3'] = 'Tổng cộng'; wb.save(tmp_path / 'source.xlsx')
    assert selection(ws, 'A1:B3', Settings()) == (1, 1, 2, 3)
    assert selection(ws, 'D100:E101', Settings()) == (4, 100, 5, 101)  # Valid beyond recorded dimensions.
    with pytest.raises(ConversionError): selection(ws, 'A1:A3', Settings())
    with pytest.raises(ConversionError): selection(ws, 'XFE1:XFE2', Settings())
    doc = document()
    excel_to_ir(tmp_path / 'source.xlsx', doc, tmp_path, Settings(), {'sheet': 'Dữ liệu', 'range': 'A1:B3'})
    doc.validate()
    cells = doc.pages[0].blocks[0].table.cells
    assert cells[-1].colspan == 2 and cells[3].text == '1,200.50'
    ws['B2'] = '=1+2'; wb.save(tmp_path / 'source.xlsx')
    with pytest.raises(ConversionError, match='Công thức'):
        excel_to_ir(tmp_path / 'source.xlsx', document(), tmp_path, Settings(), {'sheet': 'Dữ liệu'})


@pytest.mark.parametrize('suffix', ['pdf', 'docx', 'xlsx', 'png'])
def test_bad_files(tmp_path, suffix):
    path = tmp_path / ('bad.' + suffix); path.write_bytes(b'not a document')
    with pytest.raises(ConversionError): validate(path, suffix, Settings())


def test_real_structure_not_just_zip_magic(tmp_path):
    path = tmp_path / 'fake.docx'
    with zipfile.ZipFile(path, 'w') as z: z.writestr('word/document.xml', '<fake/>')
    with pytest.raises(ConversionError): validate(path, '.docx', Settings())


def test_pdf_protection_pages(tmp_path):
    import pymupdf as fitz
    path = tmp_path / 'source.pdf'
    with fitz.open() as pdf:
        pdf.new_page(); pdf.new_page(); pdf.save(path)
    with pytest.raises(ConversionError): validate(path, 'pdf', Settings(max_pages=1))
    encrypted = tmp_path / 'protected.pdf'
    with fitz.open(path) as pdf: pdf.save(encrypted, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw='owner', user_pw='test')
    with pytest.raises(ConversionError) as error: validate(encrypted, 'pdf', Settings())
    assert error.value.code == 'PROTECTED'


def test_retention_and_traversal(tmp_path):
    jobs = Jobs(tmp_path, Settings(retention_hours=0))
    directory, _ = jobs.create('..\\Tiếng Việt.docx')
    assert directory.parent == tmp_path
    with pytest.raises(ConversionError): jobs.directory('../outside')
    jobs.cleanup()
    assert not directory.exists()
    jobs.close()


def test_external_resources_rejected(tmp_path):
    path = tmp_path / 'sample.docx'
    WordDocument().save(path)
    with zipfile.ZipFile(path, 'a') as z:
        z.writestr('word/_rels/extra.rels', '<Relationships><Relationship Type="image" TargetMode="External" Target="https://example.org/a.png"/></Relationships>')
    with pytest.raises(ConversionError): validate(path, 'docx', Settings())

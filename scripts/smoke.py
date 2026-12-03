"""Three distinct fixtures per path, editability/selection/content assertions."""
import json
import sys
import uuid
from pathlib import Path
import pymupdf as fitz
from docx import Document
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ocr_app.config import ROOT, Settings
from ocr_app.pipeline import convert


def smoke():
    root = ROOT / 'artifacts' / ('integration-' + uuid.uuid4().hex[:8]); root.mkdir(parents=True)
    records = []
    for i in range(1, 4):
        cases = [(f'anh-tieng-viet-{i}.png', 'ocr_docx', {}), (f'anh-tieng-viet-{i}.jpg', 'ocr_docx', {}),
                 (f'mixed-{i}.pdf', 'pdf_docx', {}), (f'tables-{i}.pdf', 'pdf_docx', {}),
                 (f'van-ban-{i}.docx', 'docx_pdf', {}),
                 (f'bang-tinh-{i}.xlsx', 'xlsx_docx', {'sheet':'Báo cáo', 'range':'A1:D5'}),
                 (f'bang-tinh-{i}.xlsx', 'xlsx_pdf', {'sheet':'Báo cáo', 'range':'A1:D5'}),
                 (f'bang-tinh-{i}.xlsx', 'xlsx_docx', {'sheet':'Công thức', 'recalculate':True})]
        for source_name, mode, options in cases:
            directory = root / (str(len(records) + 1).zfill(2) + '-' + mode); directory.mkdir()
            try:
                result = convert(ROOT / 'samples' / source_name, directory, Settings(), {'mode':mode, **options}, str(uuid.uuid4()), source_name)
                assert result['status'] == 'succeeded', result
                path = directory / result['output']
                if path.suffix == '.pdf':
                    with fitz.open(path) as pdf:
                        text = '\n'.join(p.get_text() for p in pdf)
                        assert len(pdf) > 0
                        if mode == 'xlsx_pdf':
                            assert 'KHÔNG ĐƯỢC XUẤT' not in text and 'Vật tư' in text
                            assert len(pdf) == 1
                else:
                    doc = Document(path)
                    if mode == 'xlsx_docx':
                        assert len(doc.tables) == 1
                        if options.get('recalculate'):
                            assert doc.tables[0].cell(1, 0).text == str(9 * i)
                        else:
                            assert len(doc.tables[0].rows) == 5 and len(doc.tables[0].columns) == 4
                    elif source_name.startswith('tables'):
                        assert len(doc.tables) == 4
                    else:
                        assert 'Tiếng Việt' in ' '.join(p.text for p in doc.paragraphs)
                record = {'source': source_name, 'mode':mode, 'options':options, 'passed':True, 'result':result, 'directory':directory.name}
            except Exception as error:
                record = {'source':source_name, 'mode':mode, 'options':options, 'passed':False, 'error':str(error), 'directory':directory.name}
            records.append(record)
            print(source_name, mode, record['passed'], record.get('error',''), flush=True)
            (root / 'integration.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
    print('REPORT', root, flush=True)
    return records


if __name__ == '__main__':
    sys.exit(0 if all(r['passed'] for r in smoke()) else 1)

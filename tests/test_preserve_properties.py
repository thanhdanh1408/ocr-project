import subprocess
import sys
import zipfile
from collections import Counter

from docx import Document as WordDocument
from docx.oxml.ns import qn
from lxml import etree
import pymupdf as fitz
import pytest

from ocr_app.config import Settings, soffice
from ocr_app.ir import Block, Cell, Document, Line, Page, Table, Word
from ocr_app.layout import finalize
from ocr_app.pdf_reader import read_pdf
from ocr_app.word_builder import build_word, pdf_font
from ocr_app.office import convert_office
from ooxml_order import audit_order, NS


def sample_document():
    first = Word('Chapter', [60, 70, 108, 84], font='TimesNewRomanPSMT', size_pt=12,
                 baseline_px=81, color=0)
    last = Word('....... 1', [125, 70, 190, 86], font='Calibri', size_pt=14,
                baseline_px=83, color=0)
    line = Line([60,70,190,86], [first,last])
    table = Table(2,2,[Cell(r,c,[60+c*70,160+r*24,130+c*70,184+r*24],f'R{r}C{c}')
                      for r in range(2) for c in range(2)],[70,70])
    page = finalize(Page(0,612,792,72,'text_layer',blocks=[Block('text',line.bbox,lines=[line]),
                    Block('table',[60,160,200,208],table=table)]))
    return Document('fixture.pdf','fixture',{'options':{'layout':'preserve'}},{},pages=[page])


def test_direct_ooxml_order_and_editable_table(tmp_path):
    target=tmp_path/'fixture.docx'
    build_word(sample_document(),target,tmp_path)
    audit=audit_order(target)
    assert all(v['out_of_order_children']==0 and not v['unknown_children'] for v in audit.values()),audit
    with zipfile.ZipFile(target) as archive:
        root=etree.fromstring(archive.read('word/document.xml'))
    tables=root.xpath('//w:tbl',namespaces=NS)
    assert len(tables)==1
    assert len(tables[0].xpath('./w:tr/w:tc',namespaces=NS))==4
    children=[etree.QName(e).localname for e in tables[0].find(qn('w:tblPr'))]
    assert children[:2]==['tblStyle','tblpPr']


def test_baseline_uses_first_word_and_its_font_size(tmp_path):
    target=tmp_path/'baseline.docx'
    build_word(sample_document(),target,tmp_path)
    with zipfile.ZipFile(target) as archive:
        root=etree.fromstring(archive.read('word/document.xml'))
    frame=root.xpath('//w:framePr',namespaces=NS)[0]
    # The later, larger leader font must not move the first word up the page.
    assert int(frame.get(qn('w:y')))==round((81-12*.91)*20)


@pytest.mark.parametrize('prefix',['ABCD','ABCDEF','ABCDEFGH'])
def test_subset_font_prefix_lengths(prefix):
    assert pdf_font(prefix+'+TimesNewRomanPSMT')=='Times New Roman'
    assert pdf_font(prefix+'+UnknownFace')=='UnknownFace'


@pytest.mark.parametrize('colored,stroke,expected',[(False,False,False),(True,False,True),(False,True,True)])
def test_decoration_only_for_visible_paint(tmp_path,colored,stroke,expected):
    source=tmp_path/'decoration.pdf'
    with fitz.open() as pdf:
        page=pdf.new_page()
        page.draw_rect(fitz.Rect(10,10,400,300),color=(0,0,0) if stroke else None,
                       fill=(.2,.4,.8) if colored else (1,1,1),width=1 if stroke else 0)
        page.insert_text((60,80),'Readable native text')
        pdf.save(source)
    document=Document('decoration.pdf','test',{}, {})
    read_pdf(source,document,tmp_path,Settings(dpi=144),{})
    assert bool(document.pages[0].decoration_asset)==expected
    assert bool(list(tmp_path.glob('pdf-decoration-*.png')))==expected


def test_validation_survives_optimized_python():
    code="from ocr_app.ir import Document,Page; Document('x','x',{}, {},pages=[Page(0,0,1,72,'ocr')]).validate()"
    result=subprocess.run([sys.executable,'-O','-c',code],capture_output=True,text=True)
    assert result.returncode!=0 and 'ValueError' in result.stderr


def test_builder_table_count_validation_survives_optimized_python(tmp_path):
    code = '''
from pathlib import Path
import sys
from unittest.mock import patch
import ocr_app.word_builder as builder
from ocr_app.ir import Document,Page
factory=builder.WordDocument
calls=0
def reopen(*args,**kwargs):
    global calls
    calls+=1
    if calls==1:return factory()
    return type('IncorrectReadback',(),{'tables':[object()]})()
document=Document('fixture.pdf','test',{'options':{'layout':'preserve'}},{},pages=[Page(0,612,792,72,'text_layer')])
with patch.object(builder,'WordDocument',reopen):
    builder.build_word(document,Path(sys.argv[1])/'result.docx',Path(sys.argv[1]))
'''
    result=subprocess.run([sys.executable,'-O','-c',code,str(tmp_path)],capture_output=True,text=True)
    assert result.returncode!=0 and 'ValueError: DOCX table count mismatch' in result.stderr


@pytest.mark.parametrize('mutation',['overlap','outside','missing','transform','order','bbox'])
def test_invalid_ir_raises_value_error(mutation):
    document=sample_document();page=document.pages[0];table=page.blocks[1].table
    if mutation=='overlap':table.cells[1].col=0
    elif mutation=='outside':table.cells[0].row=-1
    elif mutation=='missing':table.cells.pop()
    elif mutation=='transform':page.source_to_page_transform=[]
    elif mutation=='order':page.blocks[1].reading_order=0
    else:page.blocks[0].bbox=[]
    with pytest.raises(ValueError):document.validate()


def test_flow_preserves_same_source_words_and_mixed_sections(tmp_path):
    source=tmp_path/'mixed.pdf'
    with fitz.open() as pdf:
        for width,height,text in [(612,792,'Portrait ALPHA'),(792,612,'Landscape BETA'),(612,792,'Portrait GAMMA')]:
            p=pdf.new_page(width=width,height=height)
            p.insert_text((70,90),text,fontname='Times-Roman',fontsize=12)
        pdf.save(source)
    ir=Document('mixed.pdf','mixed',{'options':{'layout':'preserve'}},{})
    read_pdf(source,ir,tmp_path,Settings(dpi=144),{})
    build_word(ir,tmp_path/'preserve.docx',tmp_path)
    word=WordDocument(tmp_path/'preserve.docx')
    assert [(s.page_width.pt,s.page_height.pt) for s in word.sections]==[(612,792),(792,612),(612,792)]
    ir.processing_config['options']['layout']='flow'
    build_word(ir,tmp_path/'flow.docx',tmp_path)
    with fitz.open(source) as pdf:
        original=Counter(w[4] for p in pdf for w in p.get_text('words'))
    actual=Counter(' '.join(p.text for p in WordDocument(tmp_path/'flow.docx').paragraphs).split())
    assert original==actual


@pytest.mark.skipif(not soffice(),reason='Requires LibreOffice for rendered overlap check')
def test_forced_calibri_no_rendered_word_overlap(tmp_path,monkeypatch):
    import ocr_app.word_builder as builder
    monkeypatch.setattr(builder,'pdf_font',lambda name:'Calibri')
    document=sample_document()
    # Isolate word placement from table layout; use a multi-word native line.
    document.pages[0].blocks.pop()
    build_word(document,tmp_path/'calibri.docx',tmp_path)
    rendered=convert_office(tmp_path/'calibri.docx',tmp_path/'render',tmp_path,Settings())
    with fitz.open(rendered) as pdf:
        words=pdf[0].get_text('words')
        assert len(words)>=3
        for i,a in enumerate(words):
            for b in words[i+1:]:
                overlap=fitz.Rect(a[:4]) & fitz.Rect(b[:4])
                assert overlap.is_empty or overlap.width<=.1 or overlap.height<=.1,(a,b)

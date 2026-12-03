import io
import pymupdf as fitz
from PIL import Image
from ocr_app.config import Settings
from ocr_app.ir import Document, Page, Block, Word, Line
from ocr_app.pdf_reader import read_pdf


def test_short_native_blank_rotation_avoid_ocr(tmp_path, monkeypatch):
    def no_ocr(*args, **kwargs): raise AssertionError('Unexpected OCR')
    monkeypatch.setattr('ocr_app.pdf_reader.image_page', no_ocr)
    path = tmp_path / 'test.pdf'
    with fitz.open() as pdf:
        page = pdf.new_page(); page.insert_text((80,80),'ABC'); page.set_rotation(90)
        pdf.new_page(); pdf.save(path)
    doc = Document('test.pdf','test',{}, {})
    read_pdf(path, doc, tmp_path, Settings(dpi=200), {})
    assert len(doc.pages) == 2 and all(p.source_kind == 'text_layer' for p in doc.pages)
    assert doc.pages[1].routing_reason.startswith('blank')
    assert doc.pages[0].source_to_page_transform != [1,0,0,0,1,0,0,0,1]
    for block in doc.pages[0].blocks:
        assert 0 <= block.bbox[0] < block.bbox[2] <= doc.pages[0].width_px


def test_region_ocr_not_duplicate_native_text(tmp_path, monkeypatch):
    calls=[]
    def mock_ocr(image,index,dpi,directory,settings,options,**kwargs):
        calls.append(image.shape)
        return Page(index, image.shape[1], image.shape[0], dpi,'ocr',blocks=[Block('text',[5,5,80,25],lines=[Line([5,5,80,25],[Word('SCANNED',[5,5,80,25],80)])])])
    monkeypatch.setattr('ocr_app.pdf_reader.image_page', mock_ocr)
    buffer=io.BytesIO(); Image.new('RGB',(400,200),'gray').save(buffer,format='PNG')
    path=tmp_path/'region.pdf'
    with fitz.open() as pdf:
        page=pdf.new_page();page.insert_text((50,50),'NATIVE');page.insert_image(fitz.Rect(50,200,450,400),stream=buffer.getvalue());pdf.save(path)
    doc=Document('region.pdf','test',{},{}); read_pdf(path,doc,tmp_path,Settings(dpi=200),{})
    assert len(calls)==1 and doc.pages[0].source_kind=='mixed'
    text=' '.join(w.text for b in doc.pages[0].blocks for l in b.lines for w in l.words)
    assert text.count('NATIVE')==1 and text.count('SCANNED')==1
    block=next(b for b in doc.pages[0].blocks if b.source_kind=='ocr')
    assert block.bbox[1]>500

"""Regression: compare rendered geometry, not merely a DOCX that opens."""
import io
from pathlib import Path
import pytest
import pymupdf as fitz
from PIL import Image, ImageDraw
from docx import Document
from ocr_app.config import Settings, soffice
from ocr_app.pipeline import convert
from ocr_app.office import convert_office
from ocr_app.word_builder import pdf_font


def test_font_subset_names():
    assert pdf_font('ABCDEF+TimesNewRomanPS-BoldMT') == 'Times New Roman'
    assert pdf_font('BCDEEE+ArialMT') == 'Arial'


@pytest.mark.skipif(not soffice(), reason='Requires installed LibreOffice for layout regression')
def test_pdf_layout_survives_render(tmp_path):
    source = tmp_path/'geometry.pdf'
    border = Image.new('RGB',(612,792),'white')
    ImageDraw.Draw(border).rectangle((20,20,590,770),outline='blue',width=3)
    buffer=io.BytesIO();border.save(buffer,format='PNG')
    with fitz.open() as pdf:
        p=pdf.new_page(width=612,height=792)
        p.insert_image(p.rect,stream=buffer.getvalue())
        for text,xy,size in [('TITLE',(220,100),20),('LEFT',(80,300),12),('RIGHT',(350,300),12),('BOTTOM',(80,650),12)]:
            p.insert_text(xy,text,fontsize=size,fontname='Times-Roman')
        p=pdf.new_page(width=792,height=612)
        p.insert_text((90,120),'LANDSCAPE',fontsize=14)
        pdf.save(source)
    result=convert(source,tmp_path,Settings(dpi=144),{'mode':'pdf_docx','orientation':False},'regression','geometry.pdf')
    assert result['status']=='succeeded'
    doc=Document(tmp_path/'result.docx')
    editable=' '.join(p.text for p in doc.paragraphs)
    assert all(word in editable for word in ('TITLE','LEFT','RIGHT','BOTTOM','LANDSCAPE'))
    assert len(doc.sections)==2
    rendered=convert_office(tmp_path/'result.docx',tmp_path/'render',tmp_path,Settings())
    with fitz.open(source) as original, fitz.open(rendered) as output:
        assert len(output)==len(original)==2
        for before,after in zip(original,output):
            assert abs(before.rect.width-after.rect.width)<.2
            assert abs(before.rect.height-after.rect.height)<.2
            for word in before.get_text('words'):
                hits=after.search_for(word[4])
                assert len(hits)==1,word[4]
                assert abs(hits[0].x0-word[0])<2,word[4]
                assert abs(hits[0].y0-word[1])<5,word[4]
        # The decorative bitmap must remain blue after native text is made editable.
        pix=output[0].get_pixmap(matrix=fitz.Matrix(1,1))
        r,g,b=pix.pixel(21,50)[:3]
        assert b>150 and r<100 and g<100

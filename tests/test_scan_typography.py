import cv2
import numpy as np
import pytest
from PIL import Image,ImageDraw
from docx import Document as Docx
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from ocr_app.ir import Word,Line,Block,Page,Document,Table,Cell,union
from ocr_app.word_builder import font_measure,build_word
from ocr_app.scan_style import apply_scan_styles
from ocr_app.ocr import select_reread

pytestmark=pytest.mark.skipif(font_measure('Times New Roman',False,False) is None,
                            reason='Requires reference serif fonts for raster matching')


def draw_line(image,text,baseline,bold=False,italic=False,start=100):
    font=font_measure('Times New Roman',bold,italic).font_variant(size=52)
    x=start;words=[]
    for text in text.split():
        box=font.getbbox(text,anchor='ls')
        ImageDraw.Draw(image).text((x,baseline),text,font=font,fill='black',anchor='ls')
        words.append(Word(text,[int(x+box[0]),baseline+box[1],int(x+box[2]),baseline+box[3]],95))
        x+=font.getlength(text)+14
    return Line(union([w.bbox for w in words]),words)


def test_pixel_styles_preserve_emphasis_and_stabilize_size():
    image=Image.new('RGB',(2000,1800),'white')
    regular=draw_line(image,'Ordinary printed document content',200)
    bold=draw_line(image,'IMPORTANT SECTION HEADING',350,bold=True)
    italic=draw_line(image,'Town date November year',500,italic=True)
    lines=[regular,bold,italic]
    page=Page(0,2000,1800,300,'ocr',blocks=[Block('text',union([l.bbox for l in lines]),lines=lines)])
    apply_scan_styles(np.array(image),page)
    assert all(w.flags==0 for w in regular.words)
    assert all(w.flags==16 for w in bold.words)
    assert all(w.flags==2 for w in italic.words)
    assert len({w.size_pt for l in lines for w in l.words})==1
    assert abs(regular.words[0].size_pt-12.48)<=.5


def test_raster_reread_keeps_accents_and_roman_numerals():
    image=Image.new('RGB',(1600,1200),'white')
    accent=draw_line(image,'nơi',200).words[0]
    roman=draw_line(image,'IV.',350,bold=True).words[0]
    restored=draw_line(image,'III.',500,bold=True).words[0]
    array=np.array(image)
    # A more confident second pass is not evidence for removing an accent.
    assert select_reread([accent],[Word('noi',accent.bbox,99)],array)[0].text=='nơi'
    assert select_reread([roman],[Word('JV.',roman.bbox,99)],array)[0].text=='IV.'
    incorrect=Word('IH.',restored.bbox,70)
    result=select_reread([incorrect],[restored],array)[0]
    assert result.text=='III.' and result.raw_text=='IH.'
    assert select_reread([accent,roman],[Word('merged',accent.bbox,99)],array)==[accent,roman]


def test_table_keeps_centered_bold_header_and_font(tmp_path):
    image=Image.new('RGB',(1600,2000),'white')
    header=draw_line(image,'COLUMN ONE',300,bold=True,start=300)
    box=header.bbox;center=(box[0]+box[2])/2
    cell=Cell(0,0,[center-350,200,center+350,360],header.text,lines=[header])
    table=Table(1,1,[cell],[700])
    page=Page(0,1600,2000,300,'ocr',blocks=[Block('table',cell.bbox,table=table)])
    apply_scan_styles(np.array(image),page)
    assert cell.alignment=='center' and cell.vertical_alignment=='center'
    doc=Document('scan.pdf','test',{'options':{'layout':'preserve'}},{},pages=[page])
    build_word(doc,tmp_path/'result.docx',tmp_path)
    output=Docx(tmp_path/'result.docx').tables[0].cell(0,0)
    assert output.vertical_alignment==WD_CELL_VERTICAL_ALIGNMENT.CENTER
    runs=[r for p in output.paragraphs for r in p.runs if r.text.strip()]
    assert all(r.font.name=='Times New Roman' and r.bold for r in runs)
    assert all(abs(r.font.size.pt-12.5)<=.5 for r in runs)

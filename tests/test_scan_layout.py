"""Synthetic regressions for the skewed scan / interleaved header failure."""
import cv2
import numpy as np
from PIL import Image, ImageDraw
from docx import Document as WordDocument
from ocr_app.config import Settings
from ocr_app.ir import Document, Page, Block, Line, Word
from ocr_app.tables import detect_grids, scan_grid_geometry
from ocr_app.word_builder import build_word
from ocr_app.ocr import image_page


def grid_image():
    im = Image.new('RGB', (1600, 2200), 'white')
    draw = ImageDraw.Draw(im)
    for x in (100, 450, 900, 1500):
        draw.line((x, 500, x, 1100), fill='black', width=3)
    for y in (500, 650, 800, 950, 1100):
        draw.line((100, y, 1500, y), fill='black', width=3)
    return im


def test_small_skew_recovers_complete_grid_and_transform():
    source = np.array(grid_image())
    tilted = cv2.warpAffine(source, cv2.getRotationMatrix2D((800,1100), .6, 1),
                           (1600,2200), borderValue=(255,255,255))
    assert not detect_grids(tilted)[0]
    normalized, transform, grids, _, warnings = scan_grid_geometry(tilted)
    assert len(grids) == 1
    assert len(grids[0][0]) == 4 and len(grids[0][1]) == 5
    assert not np.allclose(transform, np.eye(3))
    assert normalized.shape == source.shape and warnings
    # Text without a validated grid must not be silently deskewed.
    blank = np.full_like(source,255)
    _, unchanged, grids, _, _ = scan_grid_geometry(blank)
    assert np.array_equal(unchanged,np.eye(3)) and not grids


def test_table_ocr_is_per_cell_and_fill_in_rules_are_graphics(tmp_path, monkeypatch):
    im = grid_image(); draw=ImageDraw.Draw(im)
    # A multiline header occupies one cell, never the full table crop.
    draw.rectangle((130,530,200,550), fill='black')
    draw.rectangle((130,580,200,600), fill='black')
    for y in (1600,1660):
        for x in range(150,850,12):draw.rectangle((x,y,x+2,y+2),fill='black')
    calls=[]
    def fake_recognize(image, directory, settings, language, psm, dpi, prefix):
        calls.append((prefix,image.shape))
        return []
    monkeypatch.setattr('ocr_app.ocr.recognize',fake_recognize)
    page=image_page(np.array(im),0,300,tmp_path,Settings(),{'orientation':False})
    cells=[shape for name,shape in calls if name.startswith('cell-')]
    assert len(cells)==1 and cells[0][1]<400 and cells[0][0]<200
    assert sum(b.type=='table' for b in page.blocks)==1
    assert sum(b.type=='image' and b.asset.startswith('rule-') for b in page.blocks)==2


def test_multiline_ocr_box_cannot_inflate_word_font(tmp_path):
    words=[Word('First',[100,100,200,140]),Word('Second',[250,170,400,210])]
    line=Line([100,100,400,210],words)
    doc=Document('scan.pdf','regression',{'options':{'layout':'preserve'}},{})
    doc.pages=[Page(0,2400,3400,300,'ocr',blocks=[Block('text',line.bbox,lines=[line])])]
    build_word(doc,tmp_path/'result.docx',tmp_path)
    output=WordDocument(tmp_path/'result.docx')
    runs=[r for p in output.paragraphs for r in p.runs if r.text.strip()]
    assert runs and max(r.font.size.pt for r in runs)<14
    assert all(r.font.name=='Times New Roman' for r in runs)

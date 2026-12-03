"""Run inside the built Linux image; synthetic inputs only, output in /tmp."""
import json
from pathlib import Path
import tempfile
import sys
import uuid
sys.path.insert(0, '/app')
from docx import Document
import pymupdf
from ocr_app.config import Settings, tesseract, soffice
from ocr_app.process import run
from ocr_app.pipeline import convert


def main():
    assert tesseract() and soffice(), 'Conversion engines missing'
    languages = run([tesseract(), '--list-langs'])[0].splitlines()
    assert all(language in languages for language in ('vie','eng','osd')), languages
    cases = [('anh-tieng-viet-1.png','ocr_docx',{}), ('mixed-1.pdf','pdf_docx',{}),
             ('van-ban-1.docx','docx_pdf',{}), ('bang-tinh-1.xlsx','xlsx_docx',{'sheet':'Báo cáo','range':'A1:D5'}),
             ('bang-tinh-1.xlsx','xlsx_pdf',{'sheet':'Báo cáo','range':'A1:D5'})]
    with tempfile.TemporaryDirectory() as temporary:
        for number,(name,mode,options) in enumerate(cases):
            out=Path(temporary)/str(number);out.mkdir()
            result=convert(Path('/samples')/name,out,Settings(),{'mode':mode,**options},str(uuid.uuid4()),name)
            assert result['status']=='succeeded',result
            target=out/result['output']
            if target.suffix=='.pdf':
                with pymupdf.open(target) as pdf:
                    assert len(pdf)>0
                    assert any(page.get_text().strip() for page in pdf)
            else:
                word=Document(target)
                assert word.paragraphs or word.tables
            print(json.dumps({'mode':mode,'status':result['status']}),flush=True)


if __name__=='__main__':
    main()

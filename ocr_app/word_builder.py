from pathlib import Path
from docx import Document as WordDocument
from docx.shared import Inches, Pt, Emu
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.section import WD_SECTION_START
from docx.shared import RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
import re
import os
from functools import lru_cache
from statistics import median
from PIL import ImageFont


@lru_cache(maxsize=64)
def font_measure(family, bold, italic):
    variants = { 'Times New Roman': ('times','timesbd','timesi','timesbi'),
                 'Arial': ('arial','arialbd','ariali','arialbi'),
                 'Calibri': ('calibri','calibrib','calibrii','calibriz'),
                 'Cambria': ('cambria','cambriab','cambriai','cambriaz') }
    if family not in variants:
        return None
    stem = variants[family][int(bold)+2*int(italic)]
    for suffix in ('.ttf','.ttc'):
        path = Path(os.getenv('WINDIR','C:/Windows'))/'Fonts'/(stem+suffix)
        try:
            return ImageFont.truetype(str(path),1000)
        except OSError:
            pass
    if os.name != 'nt':
        linux_fonts = {
            'Times New Roman': ('liberation2', 'LiberationSerif'),
            'Arial': ('liberation2', 'LiberationSans'),
            'Calibri': ('crosextra', 'Carlito'),
            'Cambria': ('crosextra', 'Caladea'),
        }
        folder, face = linux_fonts[family]
        style = ('Regular', 'Bold', 'Italic', 'BoldItalic')[int(bold)+2*int(italic)]
        for directory in (folder, 'carlito', 'caladea'):
            try:
                return ImageFont.truetype(f'/usr/share/fonts/truetype/{directory}/{face}-{style}.ttf', 1000)
            except OSError:
                pass
    return None


def pdf_font(name):
    name = re.sub(r'^[A-Z]{4,8}\+', '', name or 'Arial')
    key = re.sub('[^a-z]', '', name.lower())
    if key.startswith('aptos') and (os.name != 'nt' or not (Path(os.getenv('WINDIR','C:/Windows'))/'Fonts/aptos.ttf').is_file()):
        return 'Calibri'
    for prefix, family in [('timesnewroman', 'Times New Roman'), ('arial', 'Arial'),
                           ('calibri', 'Calibri'), ('cambria', 'Cambria'),
                           ('aptos', 'Aptos'), ('courier', 'Courier New'), ('helvetica', 'Arial')]:
        if key.startswith(prefix):
            return family
    return re.sub(r'[-,](?:Bold|Italic|Regular|Oblique).*$', '', name)


def frame(paragraph, x, y, width, height):
    fmt = paragraph.paragraph_format
    fmt.space_before = fmt.space_after = Pt(0)
    fmt.keep_with_next = False
    fmt.keep_together = True
    fmt.widow_control = False
    props = OxmlElement('w:framePr')
    for key, value in {'x': round(x * 20), 'y': round(y * 20), 'w': round(width * 20),
                       'h': round(height * 20), 'hRule': 'atLeast', 'hAnchor': 'page',
                       'vAnchor': 'page', 'wrap': 'none', 'hSpace': 0, 'vSpace': 0}.items():
        props.set(qn('w:' + key), str(value))
    paragraph._p.get_or_add_pPr().insert_element_before(props, *(
        'w:' + tag for tag in (
            'widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens '
            'kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi '
            'adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents '
            'suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl '
            'divId cnfStyle rPr sectPr pPrChange').split()))


def image_path(assets, name):
    path = (assets / name).resolve()
    if not path.is_relative_to(assets.resolve()) or not path.is_file():
        raise ValueError('Invalid IR image asset')
    return path


def positioned_image(output, asset, box, scale, behind=False):
    paragraph = output.add_paragraph()
    shape = paragraph.add_run().add_picture(str(asset), width=Pt((box[2]-box[0])*scale), height=Pt((box[3]-box[1])*scale))
    inline = shape._inline
    anchor = OxmlElement('wp:anchor')
    for key, value in {'distT':'0','distB':'0','distL':'0','distR':'0','simplePos':'0',
                       'relativeHeight':'0' if behind else '1', 'behindDoc':'1' if behind else '0',
                       'locked':'0','layoutInCell':'1','allowOverlap':'1'}.items():
        anchor.set(key, value)
    simple = OxmlElement('wp:simplePos'); simple.set('x','0'); simple.set('y','0'); anchor.append(simple)
    for axis, position in [('H',box[0]), ('V',box[1])]:
        element = OxmlElement('wp:position'+axis); element.set('relativeFrom','page')
        offset = OxmlElement('wp:posOffset'); offset.text = str(round(position*scale*12700))
        element.append(offset); anchor.append(element)
    for child in list(inline):
        if child.tag == qn('wp:docPr'):
            anchor.append(OxmlElement('wp:wrapNone'))
        anchor.append(child)
    inline.getparent().replace(inline, anchor)
    paragraph.paragraph_format.space_before = paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = Pt(1)


def positioned_pages(output, document, assets):
    for pi, page in enumerate(document.pages):
        section = output.sections[0] if pi == 0 else output.add_section(WD_SECTION_START.NEW_PAGE)
        scale = 72 / (page.dpi or 300)
        section.page_width, section.page_height = Pt(page.width_px*scale), Pt(page.height_px*scale)
        section.left_margin = section.right_margin = Pt(0)
        section.top_margin = section.bottom_margin = Pt(0)
        section.header_distance = section.footer_distance = Pt(0)
        if page.decoration_asset:
            positioned_image(output, image_path(assets, page.decoration_asset), [0,0,page.width_px,page.height_px], scale, True)
        for block in sorted(page.blocks, key=lambda b: b.reading_order):
            if block.type in ('text','header','footer'):
                for line in block.lines:
                    if not line.words:
                        continue
                    paragraph = output.add_paragraph()
                    # OCR line boxes can cover two rows or tall noise. Never infer
                    # every glyph's size from the union box of such a line.
                    ocr_size = median((w.bbox[3]-w.bbox[1])*scale for w in line.words
                                      if any(c.isalnum() for c in w.text))*1.2 if any(
                                          any(c.isalnum() for c in w.text) for w in line.words) else line.height_px*scale
                    font_size = max(w.size_pt or ocr_size for w in line.words)
                    first_word = line.words[0]
                    baseline = first_word.baseline_px*scale if first_word.baseline_px is not None else None
                    first_size = first_word.size_pt or (line.height_px*scale*.8)
                    y = baseline - first_size*.91 if baseline is not None else line.bbox[1]*scale
                    width = (line.bbox[2]-line.bbox[0])*scale + max(4, font_size*.5)
                    frame(paragraph, line.bbox[0]*scale, max(0,y), min(width, page.width_px*scale-line.bbox[0]*scale), font_size*1.3)
                    paragraph.paragraph_format.line_spacing = Pt(font_size*1.15)
                    # Use explicit stops for large gaps and preserve measured word spacing.
                    for wi, word in enumerate(line.words):
                        if wi:
                            gap = (word.bbox[0]-line.words[wi-1].bbox[2])*scale
                            if gap > font_size:
                                paragraph.paragraph_format.tab_stops.add_tab_stop(Pt((word.bbox[0]-line.bbox[0])*scale))
                                paragraph.add_run('\t')
                            else:
                                spacer = paragraph.add_run(' ')
                                previous = line.words[wi-1]
                                family = pdf_font(previous.font) if previous.font else 'Times New Roman'
                                spacer.font.name = family
                                spacer.font.size = Pt(previous.size_pt or font_size)
                                spacer.bold = bool((previous.flags or 0)&16)
                                spacer.italic = bool((previous.flags or 0)&2)
                                metrics = font_measure(family,spacer.bold,spacer.italic)
                                if metrics is not None:
                                    adjustment = OxmlElement('w:spacing')
                                    adjustment.set(qn('w:val'), str(round((gap-metrics.getlength(' ')/1000*spacer.font.size.pt)*20)))
                                    spacer._element.get_or_add_rPr().insert_element_before(adjustment, *(
                                        'w:' + tag for tag in (
                                            'w kern position sz szCs highlight u effect bdr shd fitText '
                                            'vertAlign rtl cs em lang eastAsianLayout specVanish oMath rPrChange').split()))
                        run = paragraph.add_run(word.text)
                        family = pdf_font(word.font) if word.font else 'Times New Roman'
                        run.font.name = family
                        if word.font and word.font.lower().startswith('aptos') and run.font.name == 'Calibri':
                            warning = 'Font Aptos chưa có tại thư mục font hệ thống; dùng Calibri và điều chỉnh độ rộng theo PDF. Cần đối chiếu kiểu chữ với nguồn.'
                            if warning not in document.warnings:
                                document.warnings.append(warning)
                        run._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'), family)
                        run.font.size = Pt(word.size_pt or font_size)
                        run.bold = bool((word.flags or 0) & 16)
                        run.italic = bool((word.flags or 0) & 2)
                        # Native PDF justification is encoded as word coordinates.
                        # Match glyph width independently of the substitute font metrics.
                        measure = font_measure(family, run.bold, run.italic)
                        if measure is not None:
                            actual = measure.getlength(word.text)/1000*run.font.size.pt
                            if actual:
                                stretch = OxmlElement('w:w')
                                stretch.set(qn('w:val'),str(max(50,min(200,round((word.bbox[2]-word.bbox[0])*scale/actual*100)))))
                                run._element.get_or_add_rPr().insert_element_before(stretch, *(
                                    'w:' + tag for tag in (
                                        'kern position sz szCs highlight u effect bdr shd fitText '
                                        'vertAlign rtl cs em lang eastAsianLayout specVanish oMath rPrChange').split()))
                        if word.color is not None:
                            run.font.color.rgb = RGBColor.from_string(f'{word.color:06X}')
            elif block.type == 'table':
                table = add_table(output, block.table, int((block.bbox[2]-block.bbox[0])*scale*12700), scale)
                props = OxmlElement('w:tblpPr')
                for key,value in {'horzAnchor':'page','vertAnchor':'page','tblpX':round(block.bbox[0]*scale*20),
                                  'tblpY':round(block.bbox[1]*scale*20),'leftFromText':0,'rightFromText':0,
                                  'topFromText':0,'bottomFromText':0}.items():
                    props.set(qn('w:'+key), str(value))
                table._tbl.tblPr.insert_element_before(props, *(
                    'w:' + tag for tag in (
                        'tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc '
                        'tblCellSpacing tblInd tblBorders shd tblLayout tblCellMar tblLook '
                        'tblCaption tblDescription tblPrChange').split()))
                for ri,row in enumerate(table.rows):
                    cells = [c for c in block.table.cells if c.row == ri]
                    if cells:
                        row.height = Pt(max(c.bbox[3]-c.bbox[1] for c in cells)*scale)
            elif block.type == 'image' and block.asset:
                positioned_image(output, image_path(assets, block.asset), block.bbox, scale, block.source_kind == 'background')
        # A body anchor keeps blank pages and floating objects attached to this section.
        anchor = output.add_paragraph()
        anchor.paragraph_format.space_after = anchor.paragraph_format.space_before = Pt(0)
        anchor.paragraph_format.line_spacing = Pt(1)
        anchor.add_run().font.size = Pt(1)
        if page.status != 'ok':
            document.warnings.append(f'Trang {page.index+1}: {page.error or "kết quả một phần"}')


def table_run(paragraph, word, scale):
    run=paragraph.add_run(word.text)
    run.font.name=pdf_font(word.font) if word.font else 'Times New Roman'
    run.font.size=Pt(word.size_pt or 10)
    run.bold=bool((word.flags or 0)&16);run.italic=bool((word.flags or 0)&2)
    run._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),run.font.name)
    measure=font_measure(run.font.name,run.bold,run.italic)
    if word.font and measure:
        advance=measure.getlength(word.text)/1000*run.font.size.pt
        if advance:
            stretch=OxmlElement('w:w')
            stretch.set(qn('w:val'),str(max(50,min(200,round((word.bbox[2]-word.bbox[0])*scale/advance*100)))))
            run._element.get_or_add_rPr().insert_element_before(stretch,'w:sz','w:szCs')
    return run


def add_table(output, data, usable_width, scale=1):
    table = output.add_table(rows=data.n_rows, cols=data.n_cols)
    table.style = 'Table Grid'
    table.autofit = False
    if data.border_width_pt:
        margins=OxmlElement('w:tblCellMar')
        for edge in ('top','left','bottom','right'):
            value=OxmlElement('w:'+edge);value.set(qn('w:w'),'0');value.set(qn('w:type'),'dxa');margins.append(value)
        table._tbl.tblPr.insert_element_before(margins,'w:tblLook')
        borders=OxmlElement('w:tblBorders')
        for edge in ('top','left','bottom','right','insideH','insideV'):
            value=OxmlElement('w:'+edge);value.set(qn('w:val'),'single')
            value.set(qn('w:sz'),str(round(data.border_width_pt*8)));value.set(qn('w:color'),'505050');borders.append(value)
        table._tbl.tblPr.insert_element_before(borders,'w:shd','w:tblLayout','w:tblCellMar','w:tblLook')
    total = sum(data.column_widths) or data.n_cols
    for ci,column in enumerate(table.columns):
        column.width = Emu(int(usable_width*data.column_widths[ci]/total))
    for row in table.rows:
        for ci,cell in enumerate(row.cells):
            cell.width = Emu(int(usable_width*data.column_widths[ci]/total))
    for cell in data.cells:
        target = table.cell(cell.row,cell.col)
        if cell.rowspan>1 or cell.colspan>1:
            target = target.merge(table.cell(cell.row+cell.rowspan-1,cell.col+cell.colspan-1))
        target.text = ''
        if cell.lines:
            for li,line in enumerate(cell.lines):
                paragraph=target.paragraphs[0] if li==0 else target.add_paragraph()
                paragraph.alignment={'center':WD_ALIGN_PARAGRAPH.CENTER,'right':WD_ALIGN_PARAGRAPH.RIGHT}.get(cell.alignment,WD_ALIGN_PARAGRAPH.LEFT)
                paragraph.paragraph_format.line_spacing=Pt(max((w.size_pt or 10) for w in line.words)*1.05)
                for wi,word in enumerate(line.words):
                    if wi:
                        previous=line.words[wi-1]
                        spacer=paragraph.add_run(' ');spacer.font.name=previous.font or 'Times New Roman';spacer.font.size=Pt(previous.size_pt or 10)
                    table_run(paragraph,word,scale)
        else:
            target.text=cell.text
        if cell.vertical_alignment:
            target.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER if cell.vertical_alignment=='center' else WD_CELL_VERTICAL_ALIGNMENT.TOP
        for paragraph in target.paragraphs:
            paragraph.paragraph_format.space_before = paragraph.paragraph_format.space_after = Pt(0)
            for run in paragraph.runs:
                if run.font.size is None:run.font.size = Pt(10)
                if run.font.name is None:run.font.name='Times New Roman'
    return table


def build_word(document, target: Path, assets: Path):
    document.validate()
    output = WordDocument()
    options = document.processing_config.get('options', {})
    positioned = options.get('layout', 'preserve') == 'preserve' and document.source.lower().endswith('.pdf')
    if positioned:
        positioned_pages(output, document, assets)
        output.core_properties.comments = f'Task {document.task_id}; positioned editable PDF layout'
        output.save(target)
        reread = WordDocument(target)
        if len(reread.tables) != sum(b.type == 'table' for p in document.pages for b in p.blocks):
            raise ValueError('DOCX table count mismatch')
        return
    section = output.sections[0]
    section.page_width, section.page_height = Inches(8.27), Inches(11.69)
    section.left_margin = section.right_margin = Inches(.7)
    section.top_margin = section.bottom_margin = Inches(.65)
    style = output.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(11)
    style.paragraph_format.space_after = Pt(6)
    usable_width = int(section.page_width - section.left_margin - section.right_margin)
    for pi, page in enumerate(document.pages):
        if pi:
            output.add_page_break()
        if page.status != "ok":
            output.add_paragraph(f"[Trang {page.index + 1}: {page.error or 'kết quả một phần'}]")
        for block in sorted(page.blocks, key=lambda b: b.reading_order):
            if block.type in ("text", "header", "footer"):
                # Repeated margins remain visible and editable; no silent deletion.
                paragraph = output.add_paragraph(style=f"Heading {block.heading_level}" if block.heading_level else None)
                for li, line in enumerate(block.lines):
                    if li:
                        paragraph.add_run(" ")
                    for wi, word in enumerate(line.words):
                        if wi:
                            paragraph.add_run(" ")
                        run = paragraph.add_run(word.text)
                        if word.size_pt:
                            run.font.size = Pt(max(7, min(word.size_pt, 28)))
                        if word.flags is not None:
                            run.bold = bool(word.flags & 16)
                            run.italic = bool(word.flags & 2)
            elif block.type == "table":
                data = block.table
                table = output.add_table(rows=data.n_rows, cols=data.n_cols)
                table.style = "Table Grid"
                table.autofit = False
                total = sum(data.column_widths) or data.n_cols
                for ci, column in enumerate(table.columns):
                    column.width = Emu(int(usable_width * data.column_widths[ci] / total))
                for row in table.rows:
                    for ci, cell in enumerate(row.cells):
                        cell.width = Emu(int(usable_width * data.column_widths[ci] / total))
                    # Let long rows break across pages rather than disappear off-page.
                for cell in data.cells:
                    output_cell = table.cell(cell.row, cell.col)
                    if cell.rowspan > 1 or cell.colspan > 1:
                        output_cell = output_cell.merge(table.cell(cell.row + cell.rowspan - 1, cell.col + cell.colspan - 1))
                    output_cell.text = cell.text
                    for paragraph in output_cell.paragraphs:
                        paragraph.paragraph_format.space_after = Pt(3)
                        for run in paragraph.runs:
                            run.font.size = Pt(10)
                # Repeat first row when a table spans pages.
                repeat = OxmlElement("w:tblHeader")
                table.rows[0]._tr.get_or_add_trPr().append(repeat)
                output.add_paragraph()
            elif block.type == "image" and block.asset:
                asset = (assets / block.asset).resolve()
                if not asset.is_relative_to(assets.resolve()) or not asset.is_file():
                    raise ValueError("Invalid IR image asset")
                from PIL import Image
                with Image.open(asset) as image:
                    aspect = image.height / image.width
                width = min(usable_width, int(usable_width * (block.bbox[2] - block.bbox[0]) / page.width_px))
                height_limit = int(section.page_height - section.top_margin - section.bottom_margin) * .85
                width = min(width, int(height_limit / aspect))
                output.add_picture(str(asset), width=Emu(max(91440, width)))
    output.core_properties.title = "Tài liệu chuyển đổi OCR"
    output.core_properties.comments = f"Task {document.task_id}; IR {document.schema_version}"
    output.save(target)
    # Structural verification is necessary, but not a substitute for render review.
    reread = WordDocument(target)
    expected = sum(b.type == "table" for p in document.pages for b in p.blocks)
    if len(reread.tables) != expected:
        raise ValueError("DOCX table count mismatch")

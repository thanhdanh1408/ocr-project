import unicodedata
from pathlib import Path
import cv2
import pymupdf as fitz
import numpy as np
from .errors import ConversionError
from .ir import Page, Word, Block, Line, union
from .layout import text_blocks, finalize
from .tables import detect_grids, grid_block
from .ocr import image_page


def box_transform(box, matrix, scale):
    rect = fitz.Rect(box) * matrix
    return [rect.x0 * scale, rect.y0 * scale, rect.x1 * scale, rect.y1 * scale]


def text_quality(text):
    chars = [c for c in text if not c.isspace()]
    if not chars:
        return False, "Không có chữ trích xuất được"
    bad = sum(c == "\ufffd" or unicodedata.category(c) in ("Co", "Cc", "Cs") for c in chars)
    if bad / len(chars) > .05 or "(cid:" in text:
        return False, "Lớp chữ lỗi/thiếu Unicode; không kết luận là scan"
    return True, "Lớp chữ hợp lệ, không áp ngưỡng số ký tự tối thiểu"


def visible_decoration(drawing):
    """Ignore white fill-only paths; retain strokes and nonwhite fills.

    Gate raster generation only: when a page has visible art, keep all its paths
    together so white shapes can still mask underlying graphics as in the source.
    """
    fill = drawing.get('fill')
    colored_fill = (fill is not None and any(c < 1 - 1e-6 for c in fill)
                    and drawing.get('fill_opacity', 1) > 0)
    stroke = (drawing.get('color') is not None and (drawing.get('width') or 0) > 0
              and drawing.get('stroke_opacity', 1) > 0)
    return colored_fill or stroke


def read_pdf(path, document, directory, settings, options):
    with fitz.open(path) as pdf:
        for index, source in enumerate(pdf):
            scale = settings.dpi / 72
            matrix = source.rotation_matrix
            origin = fitz.Point(0, 0) * matrix
            xaxis = fitz.Point(1, 0) * matrix
            yaxis = fitz.Point(0, 1) * matrix
            transform = [(xaxis.x - origin.x) * scale, (yaxis.x - origin.x) * scale, origin.x * scale,
                         (xaxis.y - origin.y) * scale, (yaxis.y - origin.y) * scale, origin.y * scale, 0, 0, 1]
            width, height = source.rect.width * scale, source.rect.height * scale
            try:
                words_raw = source.get_text("words", sort=False)
                usable, reason = text_quality(source.get_text())
                pix = source.get_pixmap(dpi=settings.dpi, alpha=False, colorspace=fitz.csRGB)
                image = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3).copy()
                if not usable:
                    if not words_raw and np.mean(image < 240) < .001:
                        document.pages.append(Page(index, width, height, settings.dpi, "text_layer", routing_reason="blank: trang trắng đã kiểm tra ảnh kết xuất", source_to_page_transform=transform))
                        continue
                    page = image_page(image, index, settings.dpi, directory, settings, options, transform)
                    page.routing_reason = "needs_ocr: " + reason
                    document.pages.append(page)
                    continue
                native = [w for w in words_raw if w[4].strip()]
                words = [Word(w[4], box_transform(w[:4], matrix, scale)) for w in native]
                # Attach actual PDF font metadata to overlapping words; never fabricate OCR fonts.
                spans = [span for block in source.get_text("dict")["blocks"] if block["type"] == 0 for line in block["lines"] for span in line["spans"]]
                for word in words:
                    for span in spans:
                        sb = box_transform(span["bbox"], matrix, scale)
                        if sb[0] <= (word.bbox[0] + word.bbox[2]) / 2 <= sb[2] and sb[1] <= (word.bbox[1] + word.bbox[3]) / 2 <= sb[3]:
                            word.font, word.size_pt, word.flags = span["font"], span["size"], span["flags"]
                            word.baseline_px = (fitz.Point(span['origin']) * matrix).y * scale
                            word.color = span.get('color', 0)
                            break
                page = Page(index, width, height, settings.dpi, "text_layer", source_to_page_transform=transform, rotation_deg=source.rotation, routing_reason="usable_text: " + reason)
                grids, _, warnings = detect_grids(image)
                page.warnings.extend(warnings)
                selected = set()
                for xs, ys in grids:
                    block, indices = grid_block(xs, ys, words, "text_layer")
                    page.blocks.append(block)
                    selected.update(indices)
                # Keep the PDF's own line membership. Geometric regrouping can merge
                # unrelated columns or split a title and loses explicit line breaks.
                native_lines = {}
                for wi, (raw, word) in enumerate(zip(native, words)):
                    if wi not in selected:
                        native_lines.setdefault((raw[5], raw[6]), []).append(word)
                for row in native_lines.values():
                    box = union([w.bbox for w in row])
                    page.blocks.append(Block('text', box, lines=[Line(box, row)]))
                # Keep vector borders and rules as a separate, text-free decoration.
                # This is not a raster substitute for editable page text.
                if any(visible_decoration(drawing) for drawing in source.get_drawings()):
                    with fitz.open() as decoration:
                        decoration.insert_pdf(pdf, from_page=index, to_page=index)
                        drawing_page = decoration[0]
                        drawing_page.add_redact_annot(drawing_page.rect * drawing_page.derotation_matrix, fill=False, cross_out=False)
                        drawing_page.apply_redactions(images=1, graphics=0, text=0)
                        asset = f'pdf-decoration-{index}.png'
                        drawing_page.get_pixmap(dpi=144, alpha=True).save(directory / asset)
                        page.decoration_asset = asset
                for block in page.blocks:
                    block.source_kind = "text_layer"
                # Regions with images and no usable overlapping text get OCR only within that region.
                regions = []
                for info in source.get_image_info(xrefs=True):
                    box = box_transform(info["bbox"], matrix, scale)
                    x0, y0, x1, y1 = [int(v) for v in box]
                    x0, x1 = max(0, x0), min(pix.width, x1)
                    y0, y1 = max(0, y0), min(pix.height, y1)
                    if x1 <= x0 or y1 <= y0:
                        continue
                    if any(abs(x0 - r[0]) < 4 and abs(y0 - r[1]) < 4 and abs(x1 - r[2]) < 4 and abs(y1 - r[3]) < 4 for r in regions):
                        continue
                    regions.append((x0, y0, x1, y1))
                    overlapping = [w for w in words if x0 <= (w.bbox[0] + w.bbox[2]) / 2 <= x1 and y0 <= (w.bbox[1] + w.bbox[3]) / 2 <= y1]
                    area_ratio = (x1 - x0) * (y1 - y0) / (width * height)
                    # A decorative bitmap behind native text (e.g. a cover border)
                    # must survive. Inspect the bitmap itself, not the composited page:
                    # a scanned text layer has ink inside the native word boxes.
                    if overlapping and info.get('xref') and not source.rotation:
                        bitmap = fitz.Pixmap(pdf, info['xref'])
                        if bitmap.colorspace and bitmap.colorspace.n != 3:
                            bitmap = fitz.Pixmap(fitz.csRGB, bitmap)
                        pixels = np.frombuffer(bitmap.samples, np.uint8).reshape(bitmap.height,bitmap.width,bitmap.n)
                        coverage = []
                        for word in overlapping:
                            bx0,by0,bx1,by1 = word.bbox
                            l,r = [max(0,min(bitmap.width,int((v-x0)/(x1-x0)*bitmap.width))) for v in (bx0,bx1)]
                            t,b = [max(0,min(bitmap.height,int((v-y0)/(y1-y0)*bitmap.height))) for v in (by0,by1)]
                            if r>l and b>t:
                                coverage.append(float(np.mean(np.min(pixels[t:b,l:r,:3],axis=2)<220)))
                        if len(coverage)>=3 and max(coverage)<.02:
                            # Bitmap has no ink at the overlaid word locations: keep
                            # it behind editable native text, without OCRing its border.
                            asset = f'pdf-background-{index}-{len(regions)}.png'
                            smask = next((item[1] for item in source.get_images() if item[0] == info['xref']), 0)
                            if smask:
                                bitmap = fitz.Pixmap(bitmap, fitz.Pixmap(pdf, smask))
                            bitmap.save(directory / asset)
                            page.blocks.append(Block('image',[x0,y0,x1,y1],asset=asset,source_kind='background'))
                            continue
                    # A full-page scan with a sound OCR layer uses that layer without duplicate OCR.
                    if area_ratio > .8 and overlapping:
                        page.warnings.append("Giữ lớp chữ có sẵn trên ảnh phủ trang; cần đối chiếu độ đầy đủ lớp OCR với nguồn.")
                        continue
                    if overlapping:
                        continue
                    asset = f"pdf-image-{index}-{len(regions)}.png"
                    crop = image[y0:y1, x0:x1].copy()
                    Image = __import__("PIL.Image", fromlist=["Image"])
                    Image.fromarray(crop).save(directory / asset)
                    if area_ratio >= .02:
                        try:
                            region = image_page(crop, index, settings.dpi, directory, settings, {**options, "orientation": False, "deskew": False, "perspective": False})
                        except ConversionError as error:
                            page.status = "partial"
                            page.error = "Một số vùng ảnh chưa nhận dạng được; đã giữ lớp chữ và ảnh nguồn."
                            page.failed_regions.append({"bbox": [x0,y0,x1,y1], "error": error.message, "code": error.code})
                            page.blocks.append(Block("image", [x0,y0,x1,y1], asset=asset))
                            continue
                        textblocks = [b for b in region.blocks if b.type != "image"]
                        if textblocks:
                            for block in textblocks:
                                offset_block(block, x0, y0)
                            page.blocks.extend(textblocks)
                            page.source_kind = "mixed"
                            page.routing_reason += "; OCR vùng ảnh không có lớp chữ"
                            page.warnings.extend(region.warnings)
                            continue
                    page.blocks.append(Block("image", [x0, y0, x1, y1], asset=asset, source_kind="text_layer"))
                document.pages.append(finalize(page))
            except ConversionError as error:
                document.pages.append(Page(index, width, height, settings.dpi, "ocr", source_to_page_transform=transform, status="failed", error=error.message, routing_reason=error.code))


def offset_block(block, x, y):
    def shift(box):
        return [box[0] + x, box[1] + y, box[2] + x, box[3] + y]
    block.bbox = shift(block.bbox)
    for line in block.lines:
        line.bbox = shift(line.bbox)
        for word in line.words:
            word.bbox = shift(word.bbox)
    if block.table:
        for cell in block.table.cells:
            cell.bbox = shift(cell.bbox)

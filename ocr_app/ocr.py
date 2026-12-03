import re
import os
import uuid
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from .config import tesseract, tessdata
from .errors import ConversionError
from .process import run
from .ir import Word, Page, Block
from .layout import text_blocks, finalize, group_lines
from .scan_style import apply_scan_styles, style_scores
from .tables import grid_block, scan_grid_geometry
from .preprocess import preprocess


def parse_tsv(raw):
    lines = raw.splitlines()
    expected = "level page_num block_num par_num line_num word_num left top width height conf text".split()
    if not lines or lines[0].lstrip("\ufeff").split("\t") != expected:
        raise ConversionError("OCR_FORMAT", "Dữ liệu OCR không đúng cấu trúc TSV.")
    words = []
    for line in lines[1:]:
        parts = line.split("\t", 11)
        if len(parts) != 12:
            raise ConversionError("OCR_FORMAT", "Dữ liệu OCR thiếu cột TSV; xem nhật ký để kiểm tra.")
        try:
            level = int(parts[0])
            if level != 5 or not parts[11].strip():
                continue
            x, y, w, h = map(int, parts[6:10])
            confidence = float(parts[10])
            if min(w, h) <= 0:
                continue
            words.append(Word(parts[11], [x, y, x + w, y + h], confidence if confidence >= 0 else None))
        except ValueError as error:
            raise ConversionError("OCR_FORMAT", "Tọa độ hoặc điểm OCR không hợp lệ.") from error
    return words


def recognize(image, directory, settings, language="vie+eng", psm=3, dpi=None, prefix="ocr"):
    exe = tesseract()
    if not exe:
        raise ConversionError("MISSING_ENGINE", "Chưa tìm thấy Tesseract. Chạy check_env.py để kiểm tra cài đặt.")
    if language not in ("vie", "eng", "vie+eng", "eng+vie") or psm not in (3, 4, 6, 11, 12):
        raise ConversionError("OPTIONS", "Ngôn ngữ hoặc chế độ OCR không được hỗ trợ.")
    data = tessdata()
    if data and any(not (Path(data) / (lang + ".traineddata")).is_file() for lang in language.split("+")):
        raise ConversionError("MISSING_LANGUAGE", "Thiếu dữ liệu ngôn ngữ OCR đã chọn (vie/eng).")
    stem = directory / (prefix + "-" + uuid.uuid4().hex[:8])
    image_path = stem.with_suffix(".png")
    Image.fromarray(image).save(image_path)
    # Windows Tesseract builds may use ANSI argv: use ASCII relative paths inside
    # Unicode task folders rather than lossy absolute paths (e.g. Thực Tập).
    args = [exe, image_path.name, stem.name, "-l", language, "--oem", "1", "--psm", str(psm)]
    if dpi:
        args += ["--dpi", str(dpi)]
    if data:
        args += ["--tessdata-dir", os.path.relpath(data, directory)]
    # Equivalent to the shipped configs/tsv file; custom model-only tessdata
    # directories often do not include that config file.
    args += ["-c", "preserve_interword_spaces=1", "-c", "tessedit_create_tsv=1"]
    environment = dict(os.environ)
    environment.setdefault('OMP_THREAD_LIMIT','1')
    if data:
        environment["TESSDATA_PREFIX"] = os.path.relpath(data, directory)
    try:
        out, err = run(args, timeout=settings.process_timeout, cwd=directory, env=environment)
        with (directory / "engines.log").open("a", encoding="utf-8") as log:
            log.write(out + err + "\n")
        if not stem.with_suffix(".tsv").is_file():
            raise ConversionError("OCR_FORMAT", "Tesseract không tạo dữ liệu TSV; kiểm tra cấu hình engine.")
        return parse_tsv(stem.with_suffix(".tsv").read_text(encoding="utf-8"))
    finally:
        if not settings.debug:
            image_path.unlink(missing_ok=True)
            stem.with_suffix(".tsv").unlink(missing_ok=True)


def orient(image, directory, settings):
    if not tesseract() or not tessdata() or not (Path(tessdata()) / "osd.traineddata").is_file():
        return image, np.eye(3), 0, ["Không có OSD; giữ hướng ảnh hiện tại."]
    path = directory / "osd.png"
    Image.fromarray(image).save(path)
    try:
        environment = {**os.environ, "TESSDATA_PREFIX": os.path.relpath(tessdata(), directory)}
        out, _ = run([tesseract(), path.name, "stdout", "--psm", "0", "--tessdata-dir", os.path.relpath(tessdata(), directory)], settings.process_timeout, directory, environment)
        angle = int(re.search(r"Rotate:\s*(\d+)", out).group(1))
        confidence = float(re.search(r"Orientation confidence:\s*([\d.]+)", out).group(1))
        h, w = image.shape[:2]
        if confidence < 1 or angle == 0:
            return image, np.eye(3), 0, []
        if angle == 90:
            return np.rot90(image, 3).copy(), np.array([[0, -1, h], [1, 0, 0], [0, 0, 1]]), angle, []
        if angle == 180:
            return np.rot90(image, 2).copy(), np.array([[-1, 0, w], [0, -1, h], [0, 0, 1]]), angle, []
        if angle == 270:
            return np.rot90(image).copy(), np.array([[0, 1, 0], [-1, 0, w], [0, 0, 1]]), angle, []
        return image, np.eye(3), 0, []
    except (ConversionError, AttributeError, ValueError):
        return image, np.eye(3), 0, ["OSD chưa xác định được hướng (ít chữ hoặc ảnh khó); giữ nguyên hướng."]
    finally:
        if not settings.debug:
            path.unlink(missing_ok=True)


def select_reread(originals, candidates, image):
    """Keep token boundaries and require better pixel agreement for a revision."""
    if len(originals)!=len(candidates):return originals
    gray=cv2.cvtColor(image,cv2.COLOR_RGB2GRAY)
    selected=[]
    for old,new in zip(originals,candidates):
        if old.text==new.text:
            selected.append(old);continue
        overlap=max(0,min(old.bbox[2],new.bbox[2])-max(old.bbox[0],new.bbox[0]))
        if overlap<.5*min(old.bbox[2]-old.bbox[0],new.bbox[2]-new.bbox[0]) or (new.confidence or 0)<50:
            selected.append(old);continue
        alternate=Word(new.text,old.bbox)
        old_scores=style_scores(gray,old,'Times New Roman')
        new_scores=style_scores(gray,alternate,'Times New Roman')
        if old_scores and new_scores and max(v[0] for v in new_scores)>max(v[0] for v in old_scores)+.003:
            new.raw_text=old.raw_text
            selected.append(new)
        else:selected.append(old)
    return selected


def image_page(image, index, dpi, directory, settings, options, initial_transform=None):
    matrix = np.array(initial_transform if initial_transform is not None else np.eye(3)).reshape(3, 3)
    warnings, angle = [], 0
    if options.get("orientation", True):
        image, rotation, angle, warnings = orient(image, directory, settings)
        matrix = rotation @ matrix
    image, transform, stages = preprocess(image, options, directory / f"debug-{index}-{dpi or 'unknown'}dpi" if settings.debug else None)
    matrix = transform @ matrix
    image, grid_transform, grids, mask, grid_warnings = scan_grid_geometry(image)
    matrix = grid_transform @ matrix
    if not np.allclose(grid_transform, np.eye(3)):
        stages.append('table-validated-deskew')
    h, w = image.shape[:2]
    page = Page(index, w, h, dpi, "ocr", rotation_deg=angle, source_to_page_transform=matrix.ravel().tolist(), routing_reason="OCR ảnh; các bộ lọc chỉ bật theo cấu hình", warnings=warnings)
    page.preprocessing_steps = stages
    page.warnings.extend(grid_warnings)
    body = image.copy()
    language = options.get("language", "vie+eng")
    for ti, (xs, ys) in enumerate(grids):
        x0, y0, x1, y1 = xs[0], ys[0], xs[-1], ys[-1]
        crop = image[y0:y1 + 1, x0:x1 + 1].copy()
        # Remove confirmed ruling lines before recognition; geometry still uses original grid.
        ruling = cv2.dilate(mask[y0:y1 + 1, x0:x1 + 1], np.ones((3, 3), np.uint8))
        crop[ruling > 0] = 255
        # Erase antialias fringes along validated grid coordinates, not OCR text.
        radius = max(3, int((dpi or 300) / 75))
        for x in xs:
            crop[:, max(0, x - x0 - radius):x - x0 + radius + 1] = 255
        for y in ys:
            crop[max(0, y - y0 - radius):y - y0 + radius + 1, :] = 255
        # A table is not one paragraph: multiline headers in adjacent cells
        # otherwise interleave and ruling fragments become spurious characters.
        words = []
        for ri, (top, bottom) in enumerate(zip(ys, ys[1:])):
            for ci, (left, right) in enumerate(zip(xs, xs[1:])):
                inset = radius + 2
                cell = crop[top-y0+inset:bottom-y0-inset, left-x0+inset:right-x0-inset]
                if not cell.size or np.mean(cv2.cvtColor(cell, cv2.COLOR_RGB2GRAY) < 180) < .002:
                    continue
                pad = 16
                padded = cv2.copyMakeBorder(cell, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(255,255,255))
                cell_words = recognize(padded, directory, settings, language, 6, dpi,
                                       f"cell-{index}-{ti}-{ri}-{ci}")
                if 'vie' in language and language!='vie' and any(ord(c)>127 for word in cell_words for c in word.text):
                    try:
                        alternate=recognize(padded,directory,settings,'vie',6,dpi,f'cell-vie-{index}-{ti}-{ri}-{ci}')
                        before=' '.join(word.text for word in cell_words)
                        cell_words=select_reread(cell_words,alternate,padded)
                        after=' '.join(word.text for word in cell_words)
                        if before!=after:page.ocr_revisions.append({'bbox':[left,top,right,bottom],'before':before,'after':after,'method':'cell OCR with raster comparison'})
                    except ConversionError:pass
                for word in cell_words:
                    dx, dy = left+inset-pad, top+inset-pad
                    word.bbox = [word.bbox[0]+dx, word.bbox[1]+dy, word.bbox[2]+dx, word.bbox[3]+dy]
                words.extend(cell_words)
        block, _ = grid_block(xs, ys, words)
        page.blocks.append(block)
        body[max(0, y0 - 3):y1 + 4, max(0, x0 - 3):x1 + 4] = 255
    # Keep thin, long dotted fill-in rules as graphics, not hallucinated words.
    ink = cv2.threshold(cv2.cvtColor(body, cv2.COLOR_RGB2GRAY), 180, 255, cv2.THRESH_BINARY_INV)[1]
    joined = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((1, max(12, w//100)), np.uint8))
    for contour in cv2.findContours(joined, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, cw, ch = cv2.boundingRect(contour)
        if cw < w*.15 or ch > max(4, h*.006) or cw/max(1,ch) < 30:
            continue
        margin = 2
        box = [max(0,x-margin), max(0,y-margin), min(w,x+cw+margin), min(h,y+ch+margin)]
        asset = f'rule-{index}-{len(page.blocks)}.png'
        Image.fromarray(image[box[1]:box[3],box[0]:box[2]]).save(directory/asset)
        page.blocks.append(Block('image', box, asset=asset))
        body[box[1]:box[3],box[0]:box[2]] = 255
    words = recognize(body, directory, settings, language, options.get("psm", 3), dpi, f"page-{index}")
    # A local threshold and single-line pass suppress bleed-through without
    # applying a destructive filter to the whole page. Keep every revision.
    if 'vie' in language:
        for li,line in enumerate(group_lines(words)):
            if li>=16:break
            letters=[c for c in line.text if c.isalpha()]
            if len(letters)<4:continue
            x0,y0,x1,y1=[int(v) for v in line.bbox]
            left,top=max(0,x0-16),max(0,y0-16)
            local=cv2.cvtColor(body[top:min(h,y1+17),left:min(w,x1+17)],cv2.COLOR_RGB2GRAY)
            local=cv2.threshold(local,0,255,cv2.THRESH_BINARY+cv2.THRESH_OTSU)[1]
            local=cv2.cvtColor(local,cv2.COLOR_GRAY2RGB)
            heading=sum(c.isupper() for c in letters)/len(letters)>=.75
            try:
                reread=recognize(local,directory,settings,'vie' if heading else language,6,dpi,f'line-{index}-{li}')
            except ConversionError:
                page.warnings.append('Một lần đọc lại dòng OCR chưa hoàn tất; giữ kết quả nhận dạng ban đầu.')
                continue
            before_length=len(''.join(x.text for x in line.words))
            after_length=sum(len(x.text) for x in reread)
            if not reread or not before_length*.8<=after_length<=before_length*1.25:continue
            for word in reread:
                word.bbox=[word.bbox[0]+left,word.bbox[1]+top,word.bbox[2]+left,word.bbox[3]+top]
            # This is a second OCR observation, never a dictionary substitution.
            reread=select_reread(line.words,reread,image)
            before=line.text;after=' '.join(x.text for x in reread)
            if before==after:continue
            originals={id(word) for word in line.words}
            words=[word for word in words if id(word) not in originals]+reread
            page.ocr_revisions.append({'bbox':line.bbox,'before':before,'after':after,'method':'local Otsu single-line OCR'})
    page.blocks.extend(text_blocks(words, w))
    # Preserve large non-text illustrations when isolated contours can be identified.
    gray = cv2.cvtColor(body, cv2.COLOR_RGB2GRAY)
    contours, _ = cv2.findContours(cv2.threshold(gray, 220, 255, cv2.THRESH_BINARY_INV)[1], cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for contour in contours:
        x, y, cw, ch = cv2.boundingRect(contour)
        if cw * ch < w * h * .04 or cw * ch > w * h * .8:
            continue
        overlap = [word for word in words if x <= (word.bbox[0] + word.bbox[2]) / 2 <= x + cw and y <= (word.bbox[1] + word.bbox[3]) / 2 <= y + ch]
        if overlap or cv2.contourArea(contour) < cw * ch * .25:
            continue
        asset = f"figure-{index}-{len(page.blocks)}.png"
        Image.fromarray(image[y:y + ch, x:x + cw]).save(directory / asset)
        page.blocks.append(Block("image", [x, y, x + cw, y + ch], asset=asset))
    if not words and not page.blocks:
        page.warnings.append("Trang không có chữ nhận dạng được; có thể trắng, chứa hình hoặc ảnh quá mờ.")
        # Preserve nonblank pages as image but explicitly not editable OCR success.
        if np.mean(gray < 230) > .001:
            asset = f"unrecognized-{index}.png"
            Image.fromarray(image).save(directory / asset)
            page.blocks.append(Block("image", [0, 0, w, h], asset=asset))
            page.status, page.error = "partial", "Không có nội dung chữ chỉnh sửa được trên trang có hình ảnh."
    apply_scan_styles(image,page)
    if page.ocr_revisions:
        page.warnings.append('Đã nhận dạng lại một số dòng với ngưỡng ảnh cục bộ; kết quả gốc và thay đổi được giữ trong IR.')
    return finalize(page)

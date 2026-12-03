import hashlib
import importlib.metadata
import shutil
import time
from dataclasses import asdict
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
from . import __version__
from .config import tesseract, tessdata, soffice
from .errors import ConversionError
from .process import run
from .ir import Document
from .validation import validate
from .ocr import image_page
from .pdf_reader import read_pdf
from .excel import excel_to_ir, prepare_excel_pdf
from .word_builder import build_word
from .layout import mark_repeated_margins
from .office import convert_office


def versions(settings):
    result = {"app": __version__}
    for package in ("pymupdf", "python-docx", "openpyxl", "opencv-python-headless", "pillow"):
        result[package] = importlib.metadata.version(package)
    for name, exe in (("tesseract", tesseract()), ("libreoffice", soffice())):
        try:
            result[name] = run([exe, "--version"], min(15, settings.process_timeout))[0].splitlines()[0] if exe else "missing"
        except Exception:
            result[name] = "unavailable"
    if tessdata():
        result["language_data"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(tessdata()).glob("*.traineddata") if p.stem in ("vie", "eng", "osd")}
    return result


def convert(source, directory, settings, options, task_id, original_name):
    started = time.perf_counter()
    info = validate(source, source.suffix, settings)
    mode = options.get("mode")
    allowed = {"image": ["ocr_docx"], "pdf": ["pdf_docx", "ocr_docx"], "docx": ["docx_pdf"], "xlsx": ["xlsx_docx", "xlsx_pdf"]}
    if mode not in allowed[info["kind"]]:
        raise ConversionError("OPTIONS", "Kiểu chuyển đổi không phù hợp với file đầu vào.")
    if options.get("paper", "A4") not in ("A4", "Letter") or options.get("orientation_paper", "landscape") not in ("portrait", "landscape"):
        raise ConversionError("OPTIONS", "Thiết lập trang in không hợp lệ.")
    config = {**asdict(settings), "options": options}
    document = Document(original_name, task_id, config, versions(settings))
    document.processing_config["source_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    target = directory / ("result.pdf" if mode.endswith("_pdf") else "result.docx")
    if mode == "docx_pdf":
        rendered = convert_office(source, directory / "rendered", directory, settings)
        shutil.copyfile(rendered, target)
        document.warnings.append("PDF dùng LibreOffice; cần kiểm tra font và phân trang so với bản gốc trong môi trường tham chiếu.")
    elif mode == "xlsx_pdf":
        selected = prepare_excel_pdf(source, options, directory, settings, document.warnings)
        rendered = convert_office(selected, directory / "rendered", directory, settings)
        shutil.copyfile(rendered, target)
    else:
        if info["kind"] == "image":
            with Image.open(source) as image:
                orientation = image.getexif().get(274, 1)
                w, h = image.size
                transforms = {
                    1: [1, 0, 0, 0, 1, 0, 0, 0, 1], 2: [-1, 0, w, 0, 1, 0, 0, 0, 1],
                    3: [-1, 0, w, 0, -1, h, 0, 0, 1], 4: [1, 0, 0, 0, -1, h, 0, 0, 1],
                    5: [0, 1, 0, 1, 0, 0, 0, 0, 1], 6: [0, -1, h, 1, 0, 0, 0, 0, 1],
                    7: [0, -1, h, -1, 0, w, 0, 0, 1], 8: [0, 1, 0, -1, 0, w, 0, 0, 1]}
                # For photographs unknown DPI remains null; no invented metadata quality.
                normalized = np.array(ImageOps.exif_transpose(image).convert("RGB"))
                page = image_page(normalized, 0, None, directory, settings, options, transforms.get(orientation, transforms[1]))
                document.pages.append(page)
        elif info["kind"] == "pdf":
            # Both PDF modes route per page, never force OCR onto good text layers.
            read_pdf(source, document, directory, settings, options)
        else:
            excel_to_ir(source, document, directory, settings, options)
        mark_repeated_margins(document)
        document.changes.extend({'page':p.index+1,**revision} for p in document.pages for revision in p.ocr_revisions)
        document.save(directory / (task_id + ".ir.json"))
        if all(p.status == "failed" for p in document.pages):
            raise ConversionError("NO_PAGES", "Không xử lý được trang nào. Kiểm tra Tesseract và dữ liệu ngôn ngữ.")
        build_word(document, target, directory)
    # Keep provenance for Office paths too (no fabricated reader IR pages).
    document.save(directory / (task_id + ".ir.json"))
    failures = [{"page": p.index + 1, "error": p.error, "regions": p.failed_regions} for p in document.pages if p.status != "ok"]
    warnings = list(dict.fromkeys(document.warnings + [w for p in document.pages for w in p.warnings]))
    return {"status": "partial" if failures else "succeeded", "output": target.name,
            "warnings": warnings, "failed_pages": failures, "seconds": round(time.perf_counter() - started, 3),
            "page_count": len(document.pages) or None, "versions": document.tool_versions,
            "source_sha256": document.processing_config["source_sha256"]}

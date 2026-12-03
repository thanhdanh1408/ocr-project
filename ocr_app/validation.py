import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
import pymupdf as fitz
from PIL import Image
from docx import Document as WordDocument
from openpyxl import load_workbook
from .errors import ConversionError


def invalid(message="File bị hỏng hoặc không đúng định dạng đã chọn."):
    raise ConversionError("INVALID_FILE", message)


def check_package(path, kind, settings):
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > 15000 or sum(i.file_size for i in entries) > settings.max_zip_bytes:
                raise ConversionError("LIMIT", "Gói tài liệu giải nén vượt giới hạn.")
            if any(i.file_size / max(i.compress_size, 1) > settings.max_zip_ratio for i in entries):
                raise ConversionError("LIMIT", "Tỷ lệ nén tài liệu vượt giới hạn cho phép.")
            names = set(archive.namelist())
            required = {"[Content_Types].xml", "_rels/.rels", "word/document.xml" if kind == "docx" else "xl/workbook.xml"}
            if not required <= names:
                invalid()
            for info in entries:
                name = info.filename
                if ".." in PurePosixPath(name).parts or name.startswith(("/", "\\")) or info.flag_bits & 1:
                    invalid()
                low = name.lower()
                if any(s in low for s in ("vbaproject", "activex/", "embeddings/", "externallinks/")):
                    invalid("Không hỗ trợ macro, đối tượng nhúng hoặc liên kết dữ liệu ngoài.")
                if low.endswith((".xml", ".rels")):
                    data = archive.read(name)
                    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
                        invalid()
                    root = ET.fromstring(data)
                    if low.endswith(".rels"):
                        for rel in root:
                            if rel.get("TargetMode") == "External" and not rel.get("Type", "").endswith("/hyperlink"):
                                invalid("Tài liệu có tài nguyên ngoài; hãy nhúng dữ liệu vào file trước khi chuyển đổi.")
                    if low == "[content_types].xml" and b"macroenabled" in data.lower():
                        invalid("Không hỗ trợ tài liệu có macro.")
                    if low.startswith("word/") and any((e.text or e.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}instr', '')).strip().upper().startswith(("INCLUDETEXT", "INCLUDEPICTURE", "DDE", "LINK ")) for e in root.iter() if e.tag.endswith(("instrText", "fldSimple"))):
                        invalid("Tài liệu có trường liên kết ngoài chưa được hỗ trợ.")
                    if low.startswith('xl/worksheets/'):
                        for element in root.iter():
                            if element.tag.endswith('}f') and re.search(r'(WEBSERVICE|RTD|HYPERLINK|IMAGE|DDE|CUBEVALUE|SQL\.REQUEST)\s*\(|\[[^\]]+\].*!', element.text or '', re.I):
                                invalid("Công thức truy cập dịch vụ hoặc dữ liệu ngoài chưa được hỗ trợ; hãy lưu bản chỉ có giá trị.")
    except ConversionError:
        raise
    except (zipfile.BadZipFile, KeyError, ET.ParseError, OSError, RuntimeError):
        invalid()


def validate(path: Path, extension: str, settings):
    if not path.is_file() or not 0 < path.stat().st_size <= settings.max_bytes:
        raise ConversionError("LIMIT", "File rỗng hoặc vượt giới hạn dung lượng.")
    extension = extension.lower().lstrip(".")
    try:
        if extension in ("png", "jpg", "jpeg"):
            with Image.open(path) as image:
                if image.format not in ("PNG", "JPEG") or (extension == "png") != (image.format == "PNG"):
                    invalid()
                w, h = image.size
                if w * h > settings.max_pixels or max(w, h) > 20000:
                    raise ConversionError("LIMIT", "Ảnh vượt giới hạn pixel.")
                image.verify()
            return {"kind": "image", "pages": 1}
        if extension == "pdf":
            with fitz.open(path) as pdf:
                if not pdf.is_pdf:
                    invalid()
                if pdf.is_encrypted or pdf.needs_pass:
                    raise ConversionError("PROTECTED", "PDF được bảo vệ bằng mật khẩu; hãy dùng bản không mã hóa.")
                if not pdf.permissions & fitz.PDF_PERM_COPY:
                    raise ConversionError("PROTECTED", "PDF không cho phép trích xuất nội dung.")
                if not 0 < len(pdf) <= settings.max_pages:
                    raise ConversionError("LIMIT", "PDF vượt giới hạn số trang.")
                total = 0
                for page in pdf:
                    pixels = page.rect.width * page.rect.height * (settings.dpi / 72) ** 2
                    total += pixels
                    if pixels > settings.max_pixels or total > settings.max_total_pixels:
                        raise ConversionError("LIMIT", "PDF vượt giới hạn pixel khi kết xuất.")
                    for image in page.get_image_info():
                        if image["width"] * image["height"] > settings.max_pixels or max(image["width"], image["height"]) > 20000:
                            raise ConversionError("LIMIT", "Ảnh nhúng trong PDF quá lớn.")
                return {"kind": "pdf", "pages": len(pdf)}
        if extension in ("docx", "xlsx"):
            check_package(path, extension, settings)
            if extension == "docx":
                WordDocument(path)
                return {"kind": extension}
            workbook = load_workbook(path, read_only=True, data_only=False, keep_links=False)
            result = {"kind": extension, "sheets": [s.title for s in workbook if s.sheet_state == "visible"]}
            workbook.close()
            return result
    except ConversionError:
        raise
    except Exception:
        invalid()
    invalid("Chỉ hỗ trợ PNG, JPEG, PDF, DOCX và XLSX.")

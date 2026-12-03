import os
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def executable(env, name, candidates):
    value = os.getenv(env) or shutil.which(name)
    if value:
        return value
    return next((str(p) for p in candidates if p.is_file()), None)


@dataclass
class Settings:
    max_bytes: int = 20 * 1024 * 1024
    max_pages: int = 30
    max_pixels: int = 40_000_000
    max_total_pixels: int = 300_000_000
    max_zip_bytes: int = 100 * 1024 * 1024
    max_zip_ratio: int = 100
    max_cells: int = 10_000
    dpi: int = 300
    retention_hours: float = 24
    process_timeout: int = 120
    job_timeout: int = 900
    debug: bool = False

    @classmethod
    def load(cls):
        result = cls()
        for name, default in asdict(result).items():
            value = os.getenv("OCR_" + name.upper())
            if value is not None:
                setattr(result, name, value.lower() in ("1", "true") if isinstance(default, bool) else type(default)(value))
        return result


def tesseract():
    return executable("TESSERACT_CMD", "tesseract", [ROOT / "tools/ocr-env/Library/bin/tesseract.exe", ROOT / "tools/tesseract/tesseract.exe", Path("C:/Program Files/Tesseract-OCR/tesseract.exe")])


def soffice():
    return executable("SOFFICE_CMD", "soffice", [ROOT / "tools/libreoffice/program/soffice.com", ROOT / "tools/libreoffice/LibreOffice/program/soffice.com", Path("C:/Program Files/LibreOffice/program/soffice.com")])


def tessdata():
    if os.getenv("TESSDATA_PREFIX"):
        return os.getenv("TESSDATA_PREFIX")
    best = ROOT / 'tools/tessdata_best'
    if all((best/(lang+'.traineddata')).is_file() for lang in ('vie','eng','osd')):
        return str(best)
    if not tesseract():
        return None
    base = Path(tesseract()).parent
    return str(next((p for p in (base / "tessdata", base.parent / "share/tessdata", base.parent.parent / "share/tessdata") if p.is_dir()), base / "tessdata"))


def runtime():
    path = Path(os.getenv("OCR_RUNTIME", str(ROOT / "runtime"))).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path

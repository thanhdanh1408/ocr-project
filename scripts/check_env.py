import json
import os
import platform
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ocr_app.config import Settings, ROOT, runtime, tesseract, tessdata, soffice
from ocr_app.pipeline import versions
from PIL import ImageFont


def report():
    data = {"python": sys.version, "platform": platform.platform(), "cpu": platform.processor(), "tools": versions(Settings.load()), "tesseract_path": tesseract(), "tessdata": tessdata(), "soffice_path": soffice()}
    data["languages"] = {lang: bool(tessdata() and (Path(tessdata()) / (lang + ".traineddata")).is_file()) for lang in ("vie", "eng", "osd")}
    data["fonts"] = {}
    for name in ("arial.ttf", "times.ttf", "calibri.ttf", "cambria.ttc", "tahoma.ttf"):
        path = Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts" / name
        try:
            font = ImageFont.truetype(str(path), 18)
            data["fonts"][name] = {"available": True, "vietnamese_width": font.getlength("Tiếng Việt Ắ ặ ễ ộ ự Đ")}
        except OSError:
            data["fonts"][name] = {"available": False}
    with tempfile.NamedTemporaryFile(dir=runtime()):
        data["runtime_writable"] = True
    data["ready"] = bool(tesseract() and soffice() and all(data["languages"].values()))
    return data


if __name__ == "__main__":
    data = report()
    print(json.dumps(data, ensure_ascii=False, indent=2))
    sys.exit(0 if data["ready"] else 1)

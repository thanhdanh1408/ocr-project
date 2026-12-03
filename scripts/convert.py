import argparse
import json
import sys
import uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ocr_app.config import Settings
from ocr_app.pipeline import convert


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chuyển đổi cục bộ, không cần giao diện")
    parser.add_argument("source", type=Path)
    parser.add_argument("--mode", required=True, choices=["ocr_docx", "pdf_docx", "docx_pdf", "xlsx_docx", "xlsx_pdf"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sheet")
    parser.add_argument("--range")
    parser.add_argument("--recalculate", action="store_true")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument('--layout', choices=['preserve','flow'], default='preserve')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    settings = Settings.load()
    settings.debug = args.debug
    result = convert(args.source.resolve(), args.out.resolve(), settings, {"mode": args.mode, "sheet": args.sheet, "range": args.range, "recalculate": args.recalculate, 'layout': args.layout}, str(uuid.uuid4()), args.source.name)
    (args.out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))

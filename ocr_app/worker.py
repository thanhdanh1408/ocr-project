"""Isolated child process: parser, OCR and renderer faults cannot crash web server."""
import json
import logging
import sys
import time
from pathlib import Path
from .config import Settings
from .errors import ConversionError
from .pipeline import convert


def main():
    directory = Path(sys.argv[1]).resolve()
    logging.basicConfig(filename=directory / "technical.log", level=logging.INFO, encoding="utf-8")
    job = json.loads((directory / "job.json").read_text(encoding="utf-8"))
    try:
        result = convert(directory / job["source"], directory, Settings(**job["settings"]), job["options"], directory.name, job["name"])
    except ConversionError as error:
        logging.exception("Conversion failed")
        result = {"status": "failed", "code": error.code, "message": error.message}
    except Exception:
        logging.exception("Unhandled conversion failure")
        result = {"status": "failed", "code": "INTERNAL", "message": "Không chuyển đổi được tài liệu. Xem nhật ký tác vụ hoặc thử file khác."}
    result["finished_at"] = time.time()
    result["task_id"] = directory.name
    temporary = directory / "result.json.tmp"
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(directory / "result.json")


if __name__ == "__main__":
    main()

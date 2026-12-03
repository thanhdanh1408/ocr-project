import json
import sys
from pathlib import Path
from .config import Settings
from .validation import validate
from .errors import ConversionError


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    job = json.loads((directory / "job.json").read_text(encoding="utf-8"))
    source = directory / job["source"]
    try:
        result = validate(source, source.suffix, Settings(**job["settings"]))
    except ConversionError as error:
        result = {"code": error.code, "message": error.message}
    (directory / "inspection.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")

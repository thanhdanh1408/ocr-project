"""Build-time download of pinned, checksum-verified official OCR models."""
import hashlib
import json
import os
from pathlib import Path
import urllib.request


def main():
    root=Path(__file__).resolve().parents[1]
    manifest=json.loads((root/'configs/ocr-models.json').read_text())
    target=Path(os.environ['TESSDATA_PREFIX'])
    target.mkdir(parents=True,exist_ok=True)
    for name,expected in manifest['sha256'].items():
        url=f"https://raw.githubusercontent.com/{manifest['repository']}/{manifest['revision']}/{name}"
        data=urllib.request.urlopen(url,timeout=120).read()
        if hashlib.sha256(data).hexdigest()!=expected:
            raise RuntimeError(f'Model checksum mismatch: {name}')
        (target/name).write_bytes(data)
        print(f'Verified model: {name}',flush=True)


if __name__=='__main__':main()

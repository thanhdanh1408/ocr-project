"""Create an immutable evaluation lock before reading final results."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.evaluate import fingerprint_for
from ocr_app.config import ROOT


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', type=Path, default=ROOT / 'samples/manifest.json')
    parser.add_argument('--options-file', type=Path, default=ROOT / 'configs/baseline.json')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    options = json.loads(args.options_file.read_text(encoding='utf-8'))
    lock = fingerprint_for(args.manifest, options, 300)
    lock.update({'created_at': datetime.now(timezone.utc).isoformat(), 'version': 'synthetic-v1',
                 'selection_evidence': 'artifacts/tune-current-baseline/evaluation.json; artifacts/tune-current-deskew/evaluation.json',
                 'scope': 'Synthetic development gate; not real-world acceptance',
                 'thresholds': {'max_ocr_cer': .03, 'max_text_layer_cer': .001,
                                'min_table_shape_accuracy': 1.0, 'min_table_cell_content_accuracy': .9},
                 'threshold_rationale': 'Before final: tune OCR CER 1.395%, table shapes 100%, mean page cell exact-match 95.83%; require OCR <=3%, text layer <=0.1%, shapes 100%, cells >=90%, complete pages/routing and no missing or inverted reference blocks.'})
    with args.out.open('x', encoding='utf-8') as output:
        json.dump(lock, output, ensure_ascii=False, indent=2)
    print(args.out)

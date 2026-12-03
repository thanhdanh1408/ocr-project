"""Document-split evaluation with frozen final config, hashes and bootstrap CI."""
import argparse
import hashlib
import json
import platform
import random
import sys
import time
import uuid
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ocr_app.config import ROOT, Settings
from ocr_app.metrics import document_text, text_metrics, table_metrics, reading_order
from ocr_app.pipeline import convert, versions


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def code_hash():
    sha = hashlib.sha256()
    for path in sorted((ROOT / 'ocr_app').glob('*.py')):
        sha.update(path.name.encode()); sha.update(path.read_bytes())
    return sha.hexdigest()


def fingerprint_for(manifest_path, options, dpi):
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    assets = {}
    for entry in manifest['documents']:
        for key in ('file', 'truth'):
            assets[entry[key]] = digest(manifest_path.parent / entry[key])
    return {'manifest_sha256': digest(manifest_path), 'code_sha256': code_hash(),
            'evaluation_sha256': digest(Path(__file__)),
            'metrics_sha256': digest(ROOT / 'ocr_app/metrics.py'),
            'assets_sha256': assets, 'tools': versions(Settings(dpi=dpi)),
            'dpi': dpi, 'options': options}


def gate_passed(summary, thresholds):
    records = summary['records']
    return bool(records and summary['pages'] == summary['expected_pages'] and not summary['failures']
        and all(r['status'] == 'ok' and r['routing_correct'] for r in records)
        and summary['summary'].get('ocr', {}).get('micro_cer', 1) <= thresholds['max_ocr_cer']
        and summary['summary'].get('text_layer', {}).get('micro_cer', 1) <= thresholds['max_text_layer_cer']
        and (summary['table_shape_accuracy'] or 0) >= thresholds['min_table_shape_accuracy']
        and (summary['table_cell_content_accuracy'] or 0) >= thresholds['min_table_cell_content_accuracy']
        and all(r['reading_order']['missing_reference_blocks'] == 0 and r['reading_order']['inversions'] == 0 for r in records))


def evaluate(manifest_path, output, split, options, dpi=300, lock=None):
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    # No derived source ID may occur in more than one split.
    seen = {}
    for entry in manifest['documents']:
        previous = seen.setdefault(entry['source_id'], entry['split'])
        if previous != entry['split']:
            raise ValueError('Source document leakage across tune/final')
    selected = [entry for entry in manifest['documents'] if entry['split'] == split]
    if not selected or len({e['source_id'] for e in selected}) != len(selected):
        raise ValueError('Split must contain unique source documents')
    fingerprint = fingerprint_for(manifest_path, options, dpi)
    if split == 'final':
        if not lock:
            raise ValueError('Final evaluation requires a frozen config (--lock)')
        frozen = json.loads(lock.read_text(encoding='utf-8'))
        if any(frozen.get(k) != fingerprint[k] for k in fingerprint):
            raise ValueError('Code/data/config changed since lock; create a new version and disclose rerun')
    output.mkdir(parents=True, exist_ok=False)
    records, failures, durations = [], [], []
    expected_pages = sum(len(json.loads((manifest_path.parent / e['truth']).read_text(encoding='utf-8'))) for e in selected)
    for entry in manifest['documents']:
        if entry['split'] != split:
            continue
        source = manifest_path.parent / entry['file']
        truth = json.loads((manifest_path.parent / entry['truth']).read_text(encoding='utf-8'))
        directory = output / entry['source_id']; directory.mkdir()
        task_id = str(uuid.uuid4())
        started = time.perf_counter()
        try:
            result = convert(source, directory, Settings(dpi=dpi), {'mode': 'pdf_docx', **options}, task_id, source.name)
            durations.append(result['seconds'] / len(truth))
            ir = json.loads((directory / (task_id + '.ir.json')).read_text(encoding='utf-8'))
            actual_text = document_text(ir)
            for label, page, text in zip(truth, ir['pages'], actual_text, strict=True):
                predicted_tables = [b['table'] for b in page['blocks'] if b['type'] == 'table']
                block_texts = []
                for block in page['blocks']:
                    if block['type'] == 'table':
                        block_texts.append(' '.join(c['text'] for c in block['table']['cells']))
                    else:
                        block_texts.append(' '.join(' '.join(w['text'] for w in line['words']) for line in block['lines']))
                records.append({'source_id': entry['source_id'], 'group': entry['group'], 'page': page['index'], 'source_kind': page['source_kind'],
                                'expected_source': label['expected_source'], 'routing_correct': label['expected_source'] == page['source_kind'],
                                'metrics': text_metrics(label['text'], text), 'tables': table_metrics(label['tables'], predicted_tables),
                                'reading_order': reading_order(label['blocks'], block_texts), 'status': page['status'], 'source_sha256': digest(source)})
            (directory / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
            print(entry['source_id'], result['status'], round(time.perf_counter() - started, 2), flush=True)
        except Exception as error:
            failures.append({'source_id': entry['source_id'], 'error': str(error)})
            print(entry['source_id'], 'FAILED', str(error), flush=True)
    aggregates = {}
    for kind in ('ocr', 'text_layer', 'mixed'):
        subset = [record for record in records if record['source_kind'] == kind]
        if not subset:
            continue
        groups = {}
        errors, length = 0, 0
        for record in subset:
            metric = record['metrics']['cer']
            count = metric['S'] + metric['D'] + metric['I']
            errors += count; length += metric['N']
            group = groups.setdefault(record['source_id'], [0, 0])
            group[0] += count; group[1] += metric['N']
        randomizer = random.Random(20261203)
        bootstraps = []
        vals = list(groups.values())
        for _ in range(1000):
            sample = randomizer.choices(vals, k=len(vals))
            bootstraps.append(sum(s[0] for s in sample) / max(1, sum(s[1] for s in sample)))
        aggregates[kind] = {'pages': len(subset), 'documents': len(groups), 'micro_cer': errors / max(1, length), 'errors': errors, 'characters': length,
                            'cer_95ci_document_bootstrap': np.percentile(bootstraps, [2.5, 97.5]).tolist()}
    tables = [r['tables'] for r in records if r['tables']['reference_tables'] or r['tables']['predicted_tables']]
    table_denominator = sum(max(t['reference_tables'], t['predicted_tables']) for t in tables)
    summary = {'split': split, 'synthetic': manifest.get('synthetic'), 'fingerprint': fingerprint, 'platform': platform.platform(),
               'normalization': 'NFC; collapse whitespace; preserve case, punctuation and accents', 'bootstrap_seed': 20261203,
               'bootstrap_unit': 'source document, 1000 resamples; synthetic shared templates limit generalization',
               'summary': aggregates, 'pages': len(records), 'expected_pages': expected_pages, 'failures': failures,
               'table_shape_accuracy': sum(t['shape_correct'] for t in tables) / table_denominator if table_denominator else None,
               'table_count_reference': sum(t['reference_tables'] for t in tables),
               'table_cell_content_accuracy': float(np.mean([t['cell_content_accuracy'] for t in tables])) if tables else None,
               'table_cell_aggregation': 'mean of page-level cell exact-match accuracy; missing/extra cells penalized',
               'median_document_average_seconds_per_page': float(np.median(durations)) if durations else None,
               'p90_document_average_seconds_per_page': float(np.percentile(durations, 90)) if durations else None,
               'records': records}
    if split == 'final':
        thresholds = frozen['thresholds']
        summary['synthetic_gate_passed'] = gate_passed(summary, thresholds)
        summary['acceptance_note'] = 'Synthetic gate only; real-world corpus and human editable/render validation remain necessary.'
    (output / 'evaluation.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k != 'records'}, ensure_ascii=False, indent=2))
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', type=Path, default=ROOT / 'samples/manifest.json')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--split', choices=['tune', 'final'], default='tune')
    parser.add_argument('--options', default='{}', help='JSON OCR options')
    parser.add_argument('--options-file', type=Path, help='UTF-8 JSON options, avoids shell quoting issues')
    parser.add_argument('--dpi', type=int, default=300)
    parser.add_argument('--lock', type=Path)
    args = parser.parse_args()
    options = json.loads(args.options_file.read_text(encoding='utf-8')) if args.options_file else json.loads(args.options)
    result = evaluate(args.manifest, args.out.resolve(), args.split, options, args.dpi, args.lock)
    sys.exit(1 if result['failures'] or (args.split == 'final' and not result['synthetic_gate_passed']) else 0)

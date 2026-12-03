import copy
import json
from scripts.evaluate import fingerprint_for, gate_passed


def test_lock_detects_changed_labels_and_sources(tmp_path, monkeypatch):
    monkeypatch.setattr('scripts.evaluate.versions', lambda settings: {'test': '1'})
    source = tmp_path / 'source.pdf'; source.write_bytes(b'original')
    truth = tmp_path / 'truth.json'; truth.write_text('[]')
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'documents': [{'file': source.name, 'truth': truth.name}]}))
    before = fingerprint_for(manifest, {}, 300)
    truth.write_text('[{}]')
    assert before != fingerprint_for(manifest, {}, 300)
    source.write_bytes(b'changed')
    assert before['assets_sha256'][source.name] != fingerprint_for(manifest, {}, 300)['assets_sha256'][source.name]


def test_gate_rejects_missing_pages_bad_cells_and_routing():
    thresholds = {'max_ocr_cer': .03, 'max_text_layer_cer': .001,
                  'min_table_shape_accuracy': 1, 'min_table_cell_content_accuracy': .9}
    good = {'records': [{'status': 'ok', 'routing_correct': True,
                        'reading_order': {'missing_reference_blocks': 0, 'inversions': 0}}],
            'pages': 1, 'expected_pages': 1, 'failures': [], 'summary': {'ocr': {'micro_cer': .01}, 'text_layer': {'micro_cer': 0}},
            'table_shape_accuracy': 1, 'table_cell_content_accuracy': .95}
    assert gate_passed(good, thresholds)
    for key, value in [('pages', 0), ('records', []), ('table_cell_content_accuracy', .5), ('failures', ['error'])]:
        bad = copy.deepcopy(good); bad[key] = value
        assert not gate_passed(bad, thresholds)
    bad = copy.deepcopy(good); bad['records'][0]['routing_correct'] = False
    assert not gate_passed(bad, thresholds)

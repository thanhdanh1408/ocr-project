"""Evaluation rules H/N: NFC, whitespace collapse, retain case/punctuation/diacritics."""
import re
import unicodedata
from rapidfuzz.distance import Levenshtein


def normalize(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def edits(reference, predicted):
    operations = Levenshtein.editops(reference, predicted)
    counts = {"replace": 0, "delete": 0, "insert": 0}
    for operation in operations:
        counts[operation.tag] += 1
    return {"S": counts["replace"], "D": counts["delete"], "I": counts["insert"], "N": len(reference),
            "rate": len(operations) / len(reference) if len(reference) else (0.0 if not predicted else None)}


def without_diacritics(text):
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")


def text_metrics(reference, predicted):
    reference, predicted = normalize(reference), normalize(predicted)
    rwords, pwords = reference.split(), predicted.split()
    changes = Levenshtein.editops(rwords, pwords)
    tone_errors = sum(op.tag == "replace" and rwords[op.src_pos] != pwords[op.dest_pos] and without_diacritics(rwords[op.src_pos]) == without_diacritics(pwords[op.dest_pos]) and without_diacritics(rwords[op.src_pos]) != rwords[op.src_pos] for op in changes)
    marked = sum(without_diacritics(word) != word for word in rwords)
    return {"cer": edits(reference, predicted), "wer_whitespace_tokens": edits(rwords, pwords),
            "diacritic_substitutions": tone_errors, "diacritic_reference_tokens": marked,
            "diacritic_error_rate": tone_errors / marked if marked else None,
            "diacritic_rule": "aligned token substitution with identical letters after removing combining marks and mapping đ/d; deletions/insertions excluded"}


def table_metrics(reference, predicted):
    # Every missing/extra cell counts; matching by declared row/column/merge coordinates.
    def cells(tables):
        return {(ti, c["row"], c["col"], c.get("rowspan", 1), c.get("colspan", 1)): normalize(c["text"]) for ti, t in enumerate(tables) for c in t["cells"]}
    ref, pred = cells(reference), cells(predicted)
    all_keys = ref.keys() | pred.keys()
    matched = ref.keys() & pred.keys()
    shapes = sum(i < len(predicted) and r["n_rows"] == predicted[i]["n_rows"] and r["n_cols"] == predicted[i]["n_cols"] for i, r in enumerate(reference))
    return {"reference_tables": len(reference), "predicted_tables": len(predicted), "shape_correct": shapes,
            "shape_accuracy": shapes / max(len(reference), len(predicted)) if reference or predicted else None,
            "cell_content_accuracy": sum(ref[k] == pred[k] for k in matched) / len(all_keys) if all_keys else None,
            "cell_structure_accuracy": len(matched) / len(all_keys) if all_keys else None,
            "missing_cells": len(ref.keys() - pred.keys()), "extra_cells": len(pred.keys() - ref.keys())}


def reading_order(reference_blocks, predicted_blocks):
    """Align tokens independent of prediction split/merge, assign reference block IDs.

    Text similarity chooses correspondence before counting pair order. Missing and unmatched
    blocks are separately penalized; this metric never assumes equal list lengths.
    """
    from difflib import SequenceMatcher
    reference_tokens, token_ids = [], []
    for i, text in enumerate(reference_blocks):
        tokens = normalize(text).split()
        reference_tokens.extend(tokens)
        token_ids.extend([i] * len(tokens))
    # Each predicted block matched independently against reference spans, allowing reorder.
    order, unmatched = [], 0
    for text in predicted_blocks:
        tokens = normalize(text).split()
        matches = SequenceMatcher(None, reference_tokens, tokens, autojunk=False).get_matching_blocks()
        ids = [token_ids[i] for match in matches for i in range(match.a, match.a + match.size)]
        if not ids:
            unmatched += 1
        for block_id in ids:
            if not order or order[-1] != block_id:
                order.append(block_id)
    unique = list(dict.fromkeys(order))
    pairs = [(a, b) for i, a in enumerate(unique) for b in unique[i + 1:]]
    inversions = sum(a > b for a, b in pairs)
    exact_positions = sum(i == v for i, v in enumerate(unique))
    return {"reference_blocks": len(reference_blocks), "predicted_blocks": len(predicted_blocks),
            "matched_reference_order": unique, "missing_reference_blocks": len(reference_blocks) - len(unique),
            "unmatched_predicted_blocks": unmatched, "inversions": inversions,
            "matched_pair_order_accuracy": 1 - inversions / len(pairs) if pairs else None,
            "block_position_accuracy": exact_positions / max(len(reference_blocks), len(unique), 1),
            "matching": "token exact-span correspondence via SequenceMatcher; reports missing/unmatched; not layout-ground-truth equivalence"}


def document_text(ir):
    pages = []
    for page in ir["pages"]:
        texts = []
        for block in sorted(page["blocks"], key=lambda b: b["reading_order"]):
            if block["type"] == "table":
                texts.append(" ".join(c["text"] for c in sorted(block["table"]["cells"], key=lambda c: (c["row"], c["col"]))))
            else:
                texts.append(" ".join(" ".join(w["text"] for w in line["words"]) for line in block["lines"]))
        pages.append(" ".join(texts))
    return pages

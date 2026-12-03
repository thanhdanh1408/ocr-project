import re
from statistics import median
import numpy as np
from .ir import Block, Line, Table, Cell, union, mean_conf


def group_lines(words):
    rows = []
    for word in sorted(words, key=lambda w: (w.bbox[1], w.bbox[0])):
        best, score = None, 0
        for row in rows:
            box = union([w.bbox for w in row])
            overlap = max(0, min(box[3], word.bbox[3]) - max(box[1], word.bbox[1]))
            ratio = overlap / max(1, min(box[3] - box[1], word.bbox[3] - word.bbox[1]))
            if ratio >= .5 and ratio > score:
                best, score = row, ratio
        if best is None:
            rows.append([word])
        else:
            best.append(word)
    return [Line(union([w.bbox for w in row]), sorted(row, key=lambda w: w.bbox[0]), mean_conf(row)) for row in sorted(rows, key=lambda row: min(w.bbox[1] for w in row))]


def text_blocks(words, width):
    lines = group_lines(words)
    if not lines:
        return []
    heights = [l.bbox[3] - l.bbox[1] for l in lines]
    height = median(heights)
    gaps = [b.bbox[1] - a.bbox[3] for a, b in zip(lines, lines[1:]) if b.bbox[1] > a.bbox[3]]
    gap = median(gaps) if gaps else height * .5
    groups = []
    for line in lines:
        if not groups or line.bbox[1] - groups[-1][-1].bbox[3] > max(gap * 1.5, height * .65):
            groups.append([line])
        else:
            groups[-1].append(line)
    result = []
    for group in groups:
        box = union([l.bbox for l in group])
        block = Block("text", box, lines=group, confidence=mean_conf([w for l in group for w in l.words]))
        if len(group) == 1:
            line = group[0]
            text = line.text
            signals = [(box[3] - box[1]) >= height * 1.3,
                       box[2] - box[0] < width * .7 and abs((box[0] + box[2]) / 2 - width / 2) < width * .05,
                       bool(re.match(r"^(CHƯƠNG|PHẦN|MỤC|\d+\.|[IVX]+\.)", text)),
                       sum(c.isupper() for c in text) / max(1, sum(c.isalpha() for c in text)) >= .8]
            if sum(signals) >= 2:
                block.heading_level = 1
        result.append(block)
    return result


def finalize(page):
    page.blocks.sort(key=lambda b: (b.bbox[1], b.bbox[0]))
    for index, block in enumerate(page.blocks):
        block.reading_order = index
    # Warn only: a sustained vertical gutter between text clusters.
    words = [w for b in page.blocks if b.type == "text" for l in b.lines for w in l.words]
    if len(words) > 12:
        hist = np.zeros(200, dtype=int)
        for word in words:
            left, right = [max(0, min(199, int(word.bbox[i] / page.width_px * 200))) for i in (0, 2)]
            hist[left:right + 1] += 1
        for start in range(40, 150):
            if not hist[start:start + 10].any():
                x0, x1 = start * page.width_px / 200, (start + 10) * page.width_px / 200
                left = [w for w in words if w.bbox[2] <= x0]
                right = [w for w in words if w.bbox[0] >= x1]
                if left and right:
                    lbox, rbox = union([w.bbox for w in left]), union([w.bbox for w in right])
                    if min(lbox[3], rbox[3]) - max(lbox[1], rbox[1]) > page.height_px * .5:
                        page.warnings.append("Có thể có bố cục nhiều cột; cần kiểm tra thứ tự đọc trong Word.")
                        break
    return page


def mark_repeated_margins(document):
    # Conservative: no removal, retains reversible classification in IR.
    if len(document.pages) < 4:
        return
    candidates = {}
    for page in document.pages:
        for block in page.blocks:
            if block.type != "text":
                continue
            kind = "header" if block.bbox[3] < page.height_px * .08 else "footer" if block.bbox[1] > page.height_px * .92 else None
            text = " ".join(l.text for l in block.lines).strip()
            key = re.sub(r"\d+", "#", text) if re.fullmatch(r"\s*(Trang\s*)?\d+(\s*/\s*\d+)?\s*", text) else text
            if kind:
                candidates.setdefault((kind, key), []).append((page.index, block))
    for (kind, key), entries in candidates.items():
        if len({i for i, _ in entries}) >= max(3, len(document.pages) * .6):
            for _, block in entries:
                block.type = kind

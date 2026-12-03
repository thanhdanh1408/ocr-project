"""Conservative bordered grid detection; merged scan tables fall back to text."""
import cv2
import numpy as np
from .ir import Block, Cell, Table, mean_conf
from .layout import group_lines


def centers(indices, tolerance=4):
    groups = []
    for value in indices:
        if not groups or value - groups[-1][-1] > tolerance:
            groups.append([value])
        else:
            groups[-1].append(value)
    return [int(np.mean(g)) for g in groups]


def detect_grids(image):
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY) if image.ndim == 3 else image
    h, w = gray.shape
    binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    horizontal = cv2.morphologyEx(binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(15, w // 25), 1)))
    vertical = cv2.morphologyEx(binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(15, h // 35))))
    mask = cv2.bitwise_or(horizontal, vertical)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    grids, warnings = [], []
    for contour in contours:
        x, y, cw, ch = cv2.boundingRect(contour)
        if cw < w * .12 or ch < h * .025:
            continue
        xs = centers(np.where(np.sum(vertical[y:y + ch, x:x + cw] > 0, axis=0) > ch * .7)[0])
        ys = centers(np.where(np.sum(horizontal[y:y + ch, x:x + cw] > 0, axis=1) > cw * .7)[0])
        if len(xs) < 3 or len(ys) < 3:
            if len(xs) >= 2 and len(ys) >= 2:
                warnings.append("Vùng có đường kẻ chưa đủ điều kiện dựng bảng; giữ nội dung nhận dạng dạng văn bản.")
            continue
        valid = 2 <= len(xs) - 1 <= 8 and 2 <= len(ys) - 1 <= 30
        # Validate every segment including outer edges; gaps are not guessed as merged cells.
        for xx in xs:
            for ya, yb in zip(ys, ys[1:]):
                valid &= np.mean(vertical[y + ya:y + yb + 1, max(0, x + xx - 2):x + xx + 3] > 0, axis=1).astype(bool).mean() > .85
        for yy in ys:
            for xa, xb in zip(xs, xs[1:]):
                valid &= np.mean(horizontal[max(0, y + yy - 2):y + yy + 3, x + xa:x + xb + 1] > 0, axis=0).astype(bool).mean() > .85
        if valid:
            grids.append(([x + v for v in xs], [y + v for v in ys]))
        else:
            warnings.append("Không xác nhận được lưới bảng đầy đủ (có thể có ô gộp/đường kẻ đứt); giữ chữ, cần đối chiếu nguồn.")
    return grids, mask, warnings


def grid_block(xs, ys, words, source_kind="ocr"):
    cells = []
    selected = set()
    for row, (y0, y1) in enumerate(zip(ys, ys[1:])):
        for col, (x0, x1) in enumerate(zip(xs, xs[1:])):
            inside = []
            for index, word in enumerate(words):
                cx, cy = (word.bbox[0] + word.bbox[2]) / 2, (word.bbox[1] + word.bbox[3]) / 2
                if x0 <= cx < x1 and y0 <= cy < y1:
                    selected.add(index)
                    inside.append(word)
            text = "\n".join(line.text for line in group_lines(inside))
            raw = "\n".join(" ".join(w.raw_text for w in line.words) for line in group_lines(inside))
            cells.append(Cell(row, col, [x0, y0, x1, y1], text, confidence=mean_conf(inside), raw_text=raw))
    block = Block("table", [xs[0], ys[0], xs[-1], ys[-1]], table=Table(len(ys) - 1, len(xs) - 1, cells, list(np.diff(xs).astype(float))), source_kind=source_kind)
    return block, selected

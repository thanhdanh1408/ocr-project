import cv2
import numpy as np
from .ir import IDENTITY


def preprocess(image, options, debug_dir=None):
    matrix = np.eye(3)
    stages = []

    def record(name, value):
        stages.append(name)
        if debug_dir:
            debug_dir.mkdir(exist_ok=True, parents=True)
            cv2.imencode(".png", cv2.cvtColor(value, cv2.COLOR_RGB2BGR) if value.ndim == 3 else value)[1].tofile(str(debug_dir / (name + ".png")))

    record("00-original", image)
    if options.get("perspective"):
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        contours, _ = cv2.findContours(cv2.Canny(gray, 50, 150), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
            points = cv2.approxPolyDP(contour, .02 * cv2.arcLength(contour, True), True)
            if len(points) == 4 and cv2.contourArea(points) > image.shape[0] * image.shape[1] * .5:
                pts = points.reshape(4, 2).astype(np.float32)
                sums, diffs = pts.sum(axis=1), np.diff(pts, axis=1).ravel()
                ordered = np.array([pts[np.argmin(sums)], pts[np.argmin(diffs)], pts[np.argmax(sums)], pts[np.argmax(diffs)]])
                width = int(max(np.linalg.norm(ordered[1] - ordered[0]), np.linalg.norm(ordered[2] - ordered[3])))
                height = int(max(np.linalg.norm(ordered[3] - ordered[0]), np.linalg.norm(ordered[2] - ordered[1])))
                if min(width, height) > 20 and len(np.unique(ordered, axis=0)) == 4:
                    transform = cv2.getPerspectiveTransform(ordered, np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]]))
                    image = cv2.warpPerspective(image, transform, (width, height), borderValue=(255, 255, 255))
                    matrix = transform @ matrix
                    record("03-perspective", image)
                break
    if options.get("deskew"):
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        lines = cv2.HoughLinesP(cv2.Canny(gray, 50, 150), 1, np.pi / 1800, 50, minLineLength=max(30, image.shape[1] // 8), maxLineGap=20)
        if lines is not None:
            angles = [np.degrees(np.arctan2(y2 - y1, x2 - x1)) for x1, y1, x2, y2 in lines.reshape(-1, 4)]
            angles = [a for a in angles if abs(a) <= 15]
            angle = float(np.median(angles)) if angles else 0
            if .3 <= abs(angle) <= 15:
                h, w = image.shape[:2]
                rotation = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
                image = cv2.warpAffine(image, rotation, (w, h), borderValue=(255, 255, 255))
                matrix = np.vstack([rotation, [0, 0, 1]]) @ matrix
                record("04-deskew", image)
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    if options.get("clahe"):
        gray = cv2.createCLAHE(clipLimit=2, tileGridSize=(8, 8)).apply(gray)
        record("05-clahe", gray)
    if options.get("denoise"):
        gray = cv2.fastNlMeansDenoising(gray, None, 10, 7, 21)
        record("06-denoise", gray)
    if options.get("binarize"):
        gray = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
        record("07-binarize", gray)
    if any(options.get(k) for k in ("clahe", "denoise", "binarize")):
        image = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)
    return image, matrix, stages

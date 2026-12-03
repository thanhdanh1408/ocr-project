import numpy as np
import cv2
from ocr_app.preprocess import preprocess


def test_deskew_hough_shape_and_transform():
    image = np.full((600,800,3),255,dtype=np.uint8)
    for y in range(100,450,40):
        cv2.line(image, (100,y), (700,y+20), (0,0,0), 2)
    output, matrix, stages = preprocess(image, {'deskew':True})
    assert '04-deskew' in stages and matrix.shape == (3,3)
    assert not np.array_equal(matrix,np.eye(3))
    assert output.shape == image.shape

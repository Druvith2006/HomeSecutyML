import cv2
import numpy as np


def clamp_points(points, width: int, height: int) -> list[list[int]]:
    clean_points: list[list[int]] = []
    max_x = max(0, width - 1)
    max_y = max(0, height - 1)

    for point in points:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            continue

        x = max(0, min(max_x, int(round(float(point[0])))))
        y = max(0, min(max_y, int(round(float(point[1])))))
        clean_points.append([x, y])

    return clean_points


def scale_points(points: list[list[int]], scale_x: float, scale_y: float) -> list[list[int]]:
    return [
        [int(round(point[0] * scale_x)), int(round(point[1] * scale_y))]
        for point in points
    ]


def build_polygon_mask(height: int, width: int, points: list[list[int]]):
    if len(points) < 3:
        return None

    mask = np.zeros((height, width), dtype=np.uint8)
    polygon = np.array(points, dtype=np.int32)
    cv2.fillPoly(mask, [polygon], 255)
    return mask

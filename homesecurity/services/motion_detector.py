import cv2
import numpy as np


class MotionDetector:
    def __init__(
        self,
        *,
        min_area: int,
        history: int = 150,
        var_threshold: int = 45,
        detect_shadows: bool = True,
    ) -> None:
        self.min_area = max(100, int(min_area))
        self.history = history
        self.var_threshold = var_threshold
        self.detect_shadows = detect_shadows
        self.kernel = np.ones((5, 5), dtype=np.uint8)
        self.reset()

    def reset(self) -> None:
        self.subtractor = cv2.createBackgroundSubtractorMOG2(
            history=self.history,
            varThreshold=self.var_threshold,
            detectShadows=self.detect_shadows,
        )

    def detect(self, frame, roi_mask=None):
        foreground = self.subtractor.apply(frame)
        _, binary = cv2.threshold(foreground, 200, 255, cv2.THRESH_BINARY)
        binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, self.kernel, iterations=1)
        binary = cv2.dilate(binary, self.kernel, iterations=2)

        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        detections = []
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < self.min_area:
                continue

            x, y, width, height = cv2.boundingRect(contour)
            
            is_inside = True
            if roi_mask is not None:
                mask_height, mask_width = roi_mask.shape[:2]
                y_start = max(0, int(y))
                y_end = min(mask_height, int(y + height))
                x_start = max(0, int(x))
                x_end = min(mask_width, int(x + width))
                
                if y_end > y_start and x_end > x_start:
                    subregion = roi_mask[y_start:y_end, x_start:x_end]
                    
                    # 1. Check overlap ratio of bounding box area
                    overlap_pixels = np.sum(subregion == 255)
                    total_pixels = subregion.size
                    overlap_ratio = overlap_pixels / total_pixels if total_pixels > 0 else 0.0
                    
                    # 2. Check if center of the bounding box is inside ROI
                    center_x = int(x + width / 2)
                    center_y = int(y + height / 2)
                    center_inside = False
                    if 0 <= center_x < mask_width and 0 <= center_y < mask_height:
                        center_inside = bool(roi_mask[center_y, center_x] == 255)
                        
                    # 3. Check if bottom-center (where person stands) is inside ROI
                    bottom_x = int(x + width / 2)
                    bottom_y = min(mask_height - 1, int(y + height - 4))
                    bottom_inside = False
                    if 0 <= bottom_x < mask_width and 0 <= bottom_y < mask_height:
                        bottom_inside = bool(roi_mask[bottom_y, bottom_x] == 255)
                        
                    is_inside = center_inside or bottom_inside or (overlap_ratio >= 0.4)
                else:
                    is_inside = False

            detections.append(
                {
                    "x": int(x),
                    "y": int(y),
                    "width": int(width),
                    "height": int(height),
                    "area": int(area),
                    "inside_roi": is_inside,
                }
            )

        return detections, binary

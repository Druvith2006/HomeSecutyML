import cv2
import torch
import numpy as np
import sys
import os
import time
import json
from datetime import datetime
from pathlib import Path
 
# ─── CONFIG ───────────────────────────────────────────────────────────────────
MODEL_PATH  = "models/best.pt"
CONF_THRESH = 0.4
ROI_FILE    = "roi/roi.json"
ALERT_DIR   = "alerts"
YOLOV9_PATH = "yolov9"
# ──────────────────────────────────────────────────────────────────────────────
 
sys.path.insert(0, YOLOV9_PATH)
 
def load_model():
    from models.experimental import attempt_load
    model = attempt_load(MODEL_PATH, device='cpu')
    model.eval()
    print("✅ Model loaded!")
    return model
 
def load_roi():
    if os.path.exists(ROI_FILE):
        with open(ROI_FILE, "r") as f:
            data = json.load(f)
            return np.array(data["points"], dtype=np.int32)
    return None
 
def save_roi(points):
    os.makedirs("roi", exist_ok=True)
    with open(ROI_FILE, "w") as f:
        json.dump({"points": points}, f)
    print("✅ ROI saved!")
 
def point_in_roi(point, roi_pts):
    if roi_pts is None or len(roi_pts) < 3:
        return True
    return cv2.pointPolygonTest(roi_pts, point, False) >= 0
 
def draw_roi(frame, roi_pts):
    if roi_pts is not None and len(roi_pts) >= 3:
        overlay = frame.copy()
        cv2.fillPoly(overlay, [roi_pts], (0, 255, 255))
        cv2.addWeighted(overlay, 0.15, frame, 0.85, 0, frame)
        cv2.polylines(frame, [roi_pts], True, (0, 255, 255), 2)
    return frame
 
def save_alert(frame):
    os.makedirs(ALERT_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = f"{ALERT_DIR}/alert_{ts}.jpg"
    cv2.imwrite(path, frame)
    print(f"🚨 ALERT saved: {path}")
    return path
 
def detect(model, frame):
    from utils.general import non_max_suppression
    from utils.augmentations import letterbox
 
    img = letterbox(frame, 416, stride=32)[0]
    img = img.transpose((2, 0, 1))[::-1]
    img = np.ascontiguousarray(img)
    img = torch.from_numpy(img).float() / 255.0
    img = img.unsqueeze(0)
 
    with torch.no_grad():
        pred = model(img)
        if isinstance(pred, (list, tuple)):
            pred = pred[0]
        if isinstance(pred, (list, tuple)):
            pred = pred[0]
 
    pred = non_max_suppression(pred, CONF_THRESH, 0.45)
 
    detections = []
    for det in pred:
        if len(det):
            from utils.general import scale_coords
            det[:, :4] = scale_coords(img.shape[2:], det[:, :4], frame.shape).round()
            for *xyxy, conf_val, cls in det:
                x1, y1, x2, y2 = int(xyxy[0]), int(xyxy[1]), int(xyxy[2]), int(xyxy[3])
                detections.append((x1, y1, x2, y2, float(conf_val)))
    return detections
 
def run(source=0):
    model = load_model()
    roi_pts = load_roi()
 
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        print(f"❌ Cannot open: {source}")
        return
 
    print(f"✅ Running on: {'Webcam' if source == 0 else source}")
    print("Controls: R=Draw ROI | ENTER=Confirm ROI | C=Clear ROI | Q=Quit")
 
    alert_cooldown = 0
    drawing_roi    = False
    temp_pts       = []
 
    def mouse_cb(event, x, y, flags, param):
        nonlocal temp_pts
        if drawing_roi and event == cv2.EVENT_LBUTTONDOWN:
            temp_pts.append([x, y])
 
    cv2.namedWindow("Home Security", cv2.WINDOW_NORMAL)
    cv2.setMouseCallback("Home Security", mouse_cb)
 
    while True:
        ret, frame = cap.read()
        if not ret:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            continue
 
        display = frame.copy()
        draw_roi(display, roi_pts)
 
        if drawing_roi:
            for pt in temp_pts:
                cv2.circle(display, tuple(pt), 5, (0, 200, 255), -1)
            if len(temp_pts) > 1:
                cv2.polylines(display, [np.array(temp_pts, dtype=np.int32)], False, (0, 200, 255), 2)
            cv2.putText(display, "ROI MODE: Click points. ENTER=confirm ESC=cancel",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 255), 2)
        else:
            try:
                dets = detect(model, frame)
            except Exception as e:
                print(f"Detection error: {e}")
                dets = []
 
            intruder = False
            for (x1, y1, x2, y2, conf_val) in dets:
                cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
                in_roi = point_in_roi((cx, cy), roi_pts)
                color  = (0, 0, 255) if in_roi else (0, 255, 0)
                label  = f"{'INTRUDER' if in_roi else 'Person'} {conf_val:.2f}"
                cv2.rectangle(display, (x1, y1), (x2, y2), color, 2)
                cv2.putText(display, label, (x1, y1 - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
                if in_roi:
                    intruder = True
 
            now = time.time()
            if intruder and now - alert_cooldown > 5:
                alert_cooldown = now
                save_alert(display)
                flash = display.copy()
                cv2.rectangle(flash, (0, 0), (display.shape[1], display.shape[0]), (0, 0, 255), -1)
                cv2.addWeighted(flash, 0.3, display, 0.7, 0, display)
                cv2.putText(display, "INTRUDER ALERT!", (50, 80),
                            cv2.FONT_HERSHEY_DUPLEX, 1.5, (255, 255, 255), 3)
 
            status = f"ROI: {'Active' if roi_pts is not None else 'Full Frame'} | R=ROI C=Clear Q=Quit"
            cv2.putText(display, status, (10, display.shape[0] - 15),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
 
        cv2.imshow("Home Security", display)
        key = cv2.waitKey(1) & 0xFF
 
        if key == ord('q'):
            break
        elif key == ord('r') and not drawing_roi:
            drawing_roi = True
            temp_pts    = []
            print("ROI mode ON — click points on video")
        elif key == 13 and drawing_roi:
            if len(temp_pts) >= 3:
                roi_pts = np.array(temp_pts, dtype=np.int32)
                save_roi(temp_pts)
            drawing_roi = False
            temp_pts    = []
        elif key == 27 and drawing_roi:
            drawing_roi = False
            temp_pts    = []
        elif key == ord('c'):
            roi_pts = None
            print("ROI cleared")
 
    cap.release()
    cv2.destroyAllWindows()
 
if __name__ == "__main__":
    if len(sys.argv) > 1:
        src = sys.argv[1]
        try:
            src = int(src)
        except ValueError:
            pass
    else:
        src = 0
    run(src)

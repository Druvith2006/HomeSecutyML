import threading
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from ..repositories import alerts as alert_repository
from ..repositories import roi as roi_repository
from ..repositories import videos as video_repository
from ..services.motion_detector import MotionDetector
from ..services.storage import save_alert_snapshot
from ..services.notifications import send_telegram_notification, send_whatsapp_notification
from ..utils.geometry import build_polygon_mask, scale_points


class DetectionEngine:
    def __init__(
        self,
        *,
        database_path: Path,
        alert_dir: Path,
        stream_width: int,
        jpeg_quality: int,
        target_fps: float,
        alert_cooldown_seconds: float,
        motion_min_area: int,
        loop_video: bool,
        telegram_enabled: bool = False,
        telegram_token: str = "",
        telegram_chat_id: str = "",
        whatsapp_enabled: bool = False,
        whatsapp_phone: str = "",
        whatsapp_api_key: str = "",
    ) -> None:
        self.database_path = Path(database_path)
        self.alert_dir = Path(alert_dir)
        self.stream_width = max(320, int(stream_width))
        self.jpeg_quality = max(50, min(95, int(jpeg_quality)))
        self.target_fps = max(1.0, float(target_fps))
        self.alert_cooldown_seconds = max(1.0, float(alert_cooldown_seconds))
        self.motion_min_area = max(100, int(motion_min_area))
        self.loop_video = bool(loop_video)

        self.telegram_enabled = telegram_enabled
        self.telegram_token = telegram_token
        self.telegram_chat_id = telegram_chat_id
        self.whatsapp_enabled = whatsapp_enabled
        self.whatsapp_phone = whatsapp_phone
        self.whatsapp_api_key = whatsapp_api_key

        self.lock = threading.RLock()
        self.thread: threading.Thread | None = None
        self.stop_event = threading.Event()
        self.latest_frame: bytes | None = None
        self.latest_frame_id = 0
        self.last_alert_time = 0.0
        self.status_message = "Upload a video to begin."
        self.stats = {
            "fps": 0.0,
            "frame_index": 0,
            "intruder_count": 0,
            "intruder_active": False,
            "roi_ready": False,
        }
        self._set_placeholder_frame(self.status_message)

    def reset_for_video(self, video: dict | None) -> None:
        self.stop()
        if not video:
            self._update_idle_state("Upload a video to begin.", roi_ready=False)
            return

        message = "Video uploaded. Draw an ROI zone and start detection."
        self._update_idle_state(message, roi_ready=False)

    def update_roi_state(self, points: list[list[int]]) -> None:
        roi_ready = len(points) >= 3
        if self.is_running():
            with self.lock:
                self.stats["roi_ready"] = roi_ready
            return

        if roi_ready:
            self._update_idle_state("ROI saved. Start detection when ready.", roi_ready=True)
        else:
            self._update_idle_state("ROI cleared. Draw a new zone to continue.", roi_ready=False)

    def start(self) -> None:
        video = video_repository.get_active_video(self.database_path)
        if not video:
            raise ValueError("Upload a video before starting detection.")

        roi_points = roi_repository.get_roi_points(self.database_path, int(video["id"]))
        if len(roi_points) < 3:
            raise ValueError("Draw and save an ROI zone before starting detection.")

        self.stop()

        with self.lock:
            self.stop_event = threading.Event()
            self.last_alert_time = 0.0
            self.status_message = "Detection running."
            self.tracked_intrusions = []
            self.stats = {
                "fps": 0.0,
                "frame_index": 0,
                "intruder_count": 0,
                "intruder_active": False,
                "roi_ready": True,
            }
            self._set_placeholder_frame("Preparing detection stream...")
            self.thread = threading.Thread(
                target=self._run_detection,
                args=(video, roi_points),
                daemon=True,
            )
            self.thread.start()

    def stop(self) -> None:
        thread = None
        with self.lock:
            if self.thread is not None and self.thread.is_alive():
                self.stop_event.set()
                thread = self.thread

        if thread is not None:
            thread.join(timeout=3)

        with self.lock:
            self.thread = None

        active_video = video_repository.get_active_video(self.database_path)
        roi_points = (
            roi_repository.get_roi_points(self.database_path, int(active_video["id"]))
            if active_video
            else []
        )
        roi_ready = len(roi_points) >= 3

        if active_video:
            message = "Detection stopped. Preview is ready."
        else:
            message = "Upload a video to begin."
            roi_ready = False

        self._update_idle_state(message, roi_ready=roi_ready)

    def is_running(self) -> bool:
        with self.lock:
            return bool(self.thread is not None and self.thread.is_alive() and not self.stop_event.is_set())

    def get_status(self) -> dict[str, object]:
        with self.lock:
            return {
                "message": self.status_message,
                "detection": {
                    "is_running": self.is_running(),
                    "stats": dict(self.stats),
                },
            }

    def stream(self):
        last_frame_id = -1
        while True:
            with self.lock:
                frame = self.latest_frame
                frame_id = self.latest_frame_id
                running = self.is_running()

            if frame is None:
                time.sleep(0.2)
                continue

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                + f"Content-Length: {len(frame)}\r\n\r\n".encode("ascii")
                + frame
                + b"\r\n"
            )

            if not running and frame_id == last_frame_id:
                time.sleep(0.25)
            else:
                time.sleep(1.0 / self.target_fps)
            last_frame_id = frame_id

    def _update_idle_state(self, message: str, *, roi_ready: bool) -> None:
        with self.lock:
            self.status_message = message
            self.stats = {
                "fps": 0.0,
                "frame_index": 0,
                "intruder_count": 0,
                "intruder_active": False,
                "roi_ready": roi_ready,
            }
            self._set_placeholder_frame(message)

    def _run_detection(self, video: dict, roi_points: list[list[int]]) -> None:
        capture = cv2.VideoCapture(str(video["file_path"]))
        if not capture.isOpened():
            self._update_idle_state("The uploaded video could not be opened.", roi_ready=True)
            return

        source_width = int(video["width"]) or int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        source_height = int(video["height"]) or int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        source_fps = float(video["fps"] or 0) or 24.0
        output_scale = min(1.0, self.stream_width / max(source_width, 1))
        output_width = max(1, int(round(source_width * output_scale)))
        output_height = max(1, int(round(source_height * output_scale)))
        scaled_roi = scale_points(roi_points, output_scale, output_scale)
        roi_mask = build_polygon_mask(output_height, output_width, scaled_roi)
        scaled_min_area = max(500, int(self.motion_min_area * output_scale * output_scale))
        detector = MotionDetector(min_area=scaled_min_area)

        # Calculate frame skip to keep playback at 1x real-time speed
        frame_skip = max(1, int(round(source_fps / self.target_fps)))
        target_interval = 1.0 / max(1.0, min(source_fps, self.target_fps))
        frames_processed = 0
        started_at = time.perf_counter()

        try:
            while not self.stop_event.is_set():
                loop_started = time.perf_counter()
                ok, frame = capture.read()

                if not ok:
                    if not self.loop_video:
                        break
                    capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    detector.reset()
                    continue

                # Grab (skip) frames to maintain real-time speed
                if frame_skip > 1:
                    for _ in range(frame_skip - 1):
                        capture.grab()

                frame_index = int(capture.get(cv2.CAP_PROP_POS_FRAMES))
                frame = cv2.resize(frame, (output_width, output_height), interpolation=cv2.INTER_AREA)
                detections, _mask = detector.detect(frame, roi_mask=roi_mask)
                
                inside_roi_detections = [box for box in detections if box["inside_roi"]]
                outside_roi_detections = [box for box in detections if not box["inside_roi"]]
                
                # Bounding Box Persistence Tracker for Intruders
                if not hasattr(self, "tracked_intrusions"):
                    self.tracked_intrusions = []

                # Helper to calculate Intersection over Union
                def get_iou(box1, box2):
                    xA = max(box1["x"], box2["x"])
                    yA = max(box1["y"], box2["y"])
                    xB = min(box1["x"] + box1["width"], box2["x"] + box2["width"])
                    yB = min(box1["y"] + box1["height"], box2["y"] + box2["height"])
                    interArea = max(0, xB - xA) * max(0, yB - yA)
                    box1Area = box1["width"] * box1["height"]
                    box2Area = box2["width"] * box2["height"]
                    unionArea = float(box1Area + box2Area - interArea)
                    return interArea / unionArea if unionArea > 0 else 0.0

                updated_tracked = []
                matched_new_indices = set()
                
                for tracked in self.tracked_intrusions:
                    best_match_idx = -1
                    best_iou = 0.0
                    for idx, new_box in enumerate(inside_roi_detections):
                        if idx in matched_new_indices:
                            continue
                        iou = get_iou(tracked, new_box)
                        if iou > best_iou:
                            best_iou = iou
                            best_match_idx = idx
                            
                    if best_match_idx != -1 and best_iou > 0.1:
                        # Match found in ROI: update coordinates, increment frames seen, and reset missing count
                        new_box = inside_roi_detections[best_match_idx]
                        tracked["x"] = new_box["x"]
                        tracked["y"] = new_box["y"]
                        tracked["width"] = new_box["width"]
                        tracked["height"] = new_box["height"]
                        tracked["frames_missing"] = 0
                        tracked["frames_seen"] = tracked.get("frames_seen", 0) + 1
                        matched_new_indices.add(best_match_idx)
                        updated_tracked.append(tracked)
                    else:
                        # No match inside ROI. Check if it matches any detection outside ROI (exited ROI)
                        matched_outside = False
                        for out_box in outside_roi_detections:
                            if get_iou(tracked, out_box) > 0.1:
                                matched_outside = True
                                break
                        
                        if matched_outside:
                            # Object has moved outside the ROI. Drop immediately (do not persist).
                            continue
                        else:
                            # Object has not moved outside ROI, but was not detected (stopped moving).
                            # Increment missing frame count. Allow persistence only if it's a confirmed intrusion.
                            tracked["frames_missing"] += 1
                            if tracked.get("frames_seen", 0) >= 3 and tracked["frames_missing"] <= 15:
                                updated_tracked.append(tracked)
                            
                # Add any unmatched new intruder boxes
                for idx, new_box in enumerate(inside_roi_detections):
                    if idx not in matched_new_indices:
                        new_box["frames_missing"] = 0
                        new_box["frames_seen"] = 1
                        updated_tracked.append(new_box)
                        
                self.tracked_intrusions = updated_tracked
                
                # Override active inside_roi_detections list with tracked intrusions
                inside_roi_detections = [
                    {
                        "x": box["x"],
                        "y": box["y"],
                        "width": box["width"],
                        "height": box["height"],
                        "inside_roi": True
                    } for box in self.tracked_intrusions
                ]
                
                intruder_count = len(inside_roi_detections)
                intruder_active = intruder_count > 0

                annotated = self._annotate_frame(
                    frame=frame.copy(),
                    roi_points=scaled_roi,
                    inside_detections=inside_roi_detections,
                    outside_detections=outside_roi_detections,
                    frame_index=frame_index,
                    intruder_active=intruder_active,
                )

                if intruder_active and (time.time() - self.last_alert_time) >= self.alert_cooldown_seconds:
                    snapshot_name = save_alert_snapshot(annotated, self.alert_dir)
                    alert_repository.create_alert(
                        self.database_path,
                        video_id=int(video["id"]),
                        snapshot_name=snapshot_name,
                        frame_index=frame_index,
                        intruder_count=intruder_count,
                        note="Motion detected inside the protected ROI.",
                    )
                    self.last_alert_time = time.time()
                    self._trigger_notifications(intruder_count, frame_index, snapshot_name=snapshot_name)

                ok, buffer = cv2.imencode(
                    ".jpg",
                    annotated,
                    [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality],
                )
                if ok:
                    with self.lock:
                        self.latest_frame = buffer.tobytes()
                        self.latest_frame_id += 1

                frames_processed += 1
                elapsed = max(time.perf_counter() - started_at, 1e-6)
                fps = frames_processed / elapsed

                with self.lock:
                    self.status_message = (
                        "Intrusion detected inside the ROI."
                        if intruder_active
                        else "Detection running."
                    )
                    self.stats = {
                        "fps": round(fps, 1),
                        "frame_index": frame_index,
                        "intruder_count": intruder_count,
                        "intruder_active": intruder_active,
                        "roi_ready": True,
                    }

                loop_duration = time.perf_counter() - loop_started
                if loop_duration < target_interval:
                    self.stop_event.wait(target_interval - loop_duration)
        finally:
            capture.release()

        with self.lock:
            if not self.stop_event.is_set():
                self.thread = None

        self._update_idle_state("Detection finished. Preview is ready.", roi_ready=True)

    def _trigger_notifications(self, intruder_count: int, frame_index: int, snapshot_name: str | None = None) -> None:
        message = (
            f"🚨 <b>SECUREVISION AI ALERT</b>\n\n"
            f"Intruder detected inside the protected ROI zone!\n"
            f"• <b>Intruders:</b> {intruder_count}\n"
            f"• <b>Frame:</b> {frame_index}\n"
            f"• <b>Time:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )

        photo_path = self.alert_dir / snapshot_name if snapshot_name else None

        if self.telegram_enabled:
            threading.Thread(
                target=send_telegram_notification,
                args=(self.telegram_token, self.telegram_chat_id, message, photo_path),
                daemon=True,
            ).start()

        if self.whatsapp_enabled:
            whatsapp_message = (
                f"🚨 *SECUREVISION AI ALERT*\n\n"
                f"Intruder detected inside the protected ROI zone!\n"
                f"• *Intruders:* {intruder_count}\n"
                f"• *Frame:* {frame_index}\n"
                f"• *Time:* {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            )
            threading.Thread(
                target=send_whatsapp_notification,
                args=(self.whatsapp_phone, self.whatsapp_api_key, whatsapp_message),
                daemon=True,
            ).start()

    def _annotate_frame(
        self,
        *,
        frame,
        roi_points: list[list[int]],
        inside_detections: list[dict[str, int]],
        outside_detections: list[dict[str, int]],
        frame_index: int,
        intruder_active: bool,
    ):
        overlay = frame.copy()

        if len(roi_points) >= 3:
            polygon = np.array(roi_points, dtype=np.int32)
            cv2.fillPoly(overlay, [polygon], (28, 92, 64))
            cv2.addWeighted(overlay, 0.24, frame, 0.76, 0, frame)
            cv2.polylines(frame, [polygon], True, (79, 255, 181), 2, cv2.LINE_AA)

        # Draw red boxes for intrusions (inside ROI)
        for box in inside_detections:
            top_left = (box["x"], box["y"])
            bottom_right = (box["x"] + box["width"], box["y"] + box["height"])
            color = (32, 101, 255) # Orange-Red BGR
            cv2.rectangle(frame, top_left, bottom_right, color, 2)
            cv2.putText(
                frame,
                "Intruder",
                (box["x"], max(24, box["y"] - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                color,
                2,
                cv2.LINE_AA,
            )

        # Draw green boxes for people/motion outside ROI (disabled per user request)
        pass

        status_text = "INTRUSION" if intruder_active else "SCANNING"
        status_color = (0, 81, 255) if intruder_active else (79, 255, 181)
        cv2.rectangle(frame, (0, 0), (frame.shape[1], 48), (12, 18, 26), -1)
        cv2.putText(
            frame,
            f"{status_text}  |  Frame {frame_index}",
            (18, 31),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75,
            status_color,
            2,
            cv2.LINE_AA,
        )

        return frame

    def _set_placeholder_frame(self, message: str) -> None:
        canvas = np.full((540, 960, 3), (8, 14, 23), dtype=np.uint8)
        cv2.rectangle(canvas, (38, 48), (922, 492), (19, 31, 46), 2)
        cv2.putText(
            canvas,
            "Home Security Control Center",
            (70, 180),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (92, 255, 195),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            canvas,
            message[:60],
            (70, 250),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (226, 235, 244),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            canvas,
            "Upload video -> Save ROI -> Start Detection",
            (70, 320),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (143, 166, 190),
            2,
            cv2.LINE_AA,
        )

        ok, buffer = cv2.imencode(
            ".jpg",
            canvas,
            [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality],
        )
        if ok:
            self.latest_frame = buffer.tobytes()
            self.latest_frame_id += 1

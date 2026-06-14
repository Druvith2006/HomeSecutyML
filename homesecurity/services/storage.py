from datetime import datetime
from pathlib import Path
from uuid import uuid4

import cv2
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename


def is_allowed_video(filename: str, allowed_extensions: set[str]) -> bool:
    suffix = Path(filename).suffix.lower()
    return bool(filename) and suffix in allowed_extensions


def save_upload(file_storage: FileStorage, upload_dir: str | Path) -> Path:
    upload_root = Path(upload_dir)
    upload_root.mkdir(parents=True, exist_ok=True)

    original_name = secure_filename(file_storage.filename or "video.mp4")
    suffix = Path(original_name).suffix.lower() or ".mp4"
    stored_name = f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:8]}{suffix}"

    target_path = upload_root / stored_name
    file_storage.save(target_path)
    return target_path


def read_video_metadata(video_path: str | Path) -> dict[str, float | int]:
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise ValueError("The uploaded file could not be opened as a video.")

    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 0)
    frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration = round(frame_count / fps, 2) if fps > 0 and frame_count > 0 else 0.0
    capture.release()

    if width <= 0 or height <= 0:
        raise ValueError("The uploaded file does not contain readable video frames.")

    return {
        "width": width,
        "height": height,
        "fps": round(fps, 2) if fps > 0 else 0.0,
        "frame_count": frame_count,
        "duration": duration,
    }


def save_alert_snapshot(frame, alert_dir: str | Path) -> str:
    alert_root = Path(alert_dir)
    alert_root.mkdir(parents=True, exist_ok=True)

    filename = f"alert-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.jpg"
    cv2.imwrite(
        str(alert_root / filename),
        frame,
        [int(cv2.IMWRITE_JPEG_QUALITY), 88],
    )
    return filename

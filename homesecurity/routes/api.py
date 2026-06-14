from pathlib import Path

from flask import Blueprint, Response, current_app, jsonify, request, url_for

from ..repositories import alerts as alert_repository
from ..repositories import roi as roi_repository
from ..repositories import videos as video_repository
from ..services.storage import is_allowed_video, read_video_metadata, save_upload
from ..utils.geometry import clamp_points


api_bp = Blueprint("api", __name__)


def _database_path() -> Path:
    return Path(current_app.config["DATABASE_PATH"])


def _engine():
    return current_app.extensions["detection_engine"]


def _serialize_video(video: dict | None):
    if video is None:
        return None

    payload = dict(video)
    payload["preview_url"] = url_for("uploaded_media", filename=video["stored_name"])
    return payload


def _serialize_alert(alert: dict):
    payload = dict(alert)
    payload["snapshot_url"] = url_for("alert_media", filename=alert["snapshot_name"])
    return payload


def _status_payload() -> dict[str, object]:
    database_path = _database_path()
    engine_status = _engine().get_status()
    active_video = video_repository.get_active_video(database_path)
    roi_points = (
        roi_repository.get_roi_points(database_path, int(active_video["id"]))
        if active_video
        else []
    )
    alert_rows = (
        alert_repository.list_alerts(
            database_path,
            video_id=int(active_video["id"]),
            limit=20,
        )
        if active_video
        else []
    )
    alert_items = [_serialize_alert(item) for item in alert_rows]

    engine_status["video"] = _serialize_video(active_video)
    engine_status["roi"] = {
        "points": roi_points,
        "is_ready": len(roi_points) >= 3,
    }
    engine_status["alerts"] = {
        "count": len(alert_items),
        "items": alert_items,
    }
    return engine_status


@api_bp.get("/status")
def get_status():
    return jsonify(_status_payload())


@api_bp.post("/videos")
def upload_video():
    video_file = request.files.get("video")
    if video_file is None or not video_file.filename:
        return jsonify({"error": "Choose a video file before uploading."}), 400

    if not is_allowed_video(video_file.filename, set(current_app.config["ALLOWED_VIDEO_EXTENSIONS"])):
        return jsonify({"error": "Unsupported video format."}), 400

    engine = _engine()
    engine.stop()

    try:
        saved_path = save_upload(video_file, current_app.config["UPLOAD_DIR"])
        metadata = read_video_metadata(saved_path)
        active_video = video_repository.activate_video(
            _database_path(),
            original_name=video_file.filename,
            stored_name=saved_path.name,
            file_path=str(saved_path),
            width=int(metadata["width"]),
            height=int(metadata["height"]),
            fps=float(metadata["fps"]),
            duration=float(metadata["duration"]),
        )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    engine.reset_for_video(active_video)

    payload = _status_payload()
    payload["message"] = "Video uploaded successfully."
    return jsonify(payload), 201


@api_bp.post("/roi")
def save_roi():
    active_video = video_repository.get_active_video(_database_path())
    if active_video is None:
        return jsonify({"error": "Upload a video before saving an ROI zone."}), 400

    payload = request.get_json(silent=True) or {}
    points = payload.get("points", [])
    if not isinstance(points, list):
        return jsonify({"error": "ROI points must be provided as a list."}), 400

    clean_points = clamp_points(points, int(active_video["width"]), int(active_video["height"]))
    if len(clean_points) < 3:
        return jsonify({"error": "Add at least three ROI points before saving."}), 400

    roi_repository.save_roi(_database_path(), int(active_video["id"]), clean_points)
    _engine().update_roi_state(clean_points)
    return jsonify(_status_payload())


@api_bp.delete("/roi")
def clear_roi():
    active_video = video_repository.get_active_video(_database_path())
    if active_video is None:
        return jsonify({"error": "No active video is loaded."}), 400

    roi_repository.clear_roi(_database_path(), int(active_video["id"]))
    _engine().update_roi_state([])
    return jsonify(_status_payload())


@api_bp.post("/detection/start")
def start_detection():
    try:
        _engine().start()
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    return jsonify(_status_payload())


@api_bp.post("/detection/stop")
def stop_detection():
    _engine().stop()
    return jsonify(_status_payload())


@api_bp.get("/detection/stream")
def detection_stream():
    response = Response(
        _engine().stream(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@api_bp.get("/alerts")
def list_alerts():
    payload = _status_payload()["alerts"]
    return jsonify(payload)


@api_bp.delete("/alerts")
def clear_alerts():
    active_video = video_repository.get_active_video(_database_path())
    if active_video is None:
        return jsonify({"error": "No active video is loaded."}), 400

    alert_repository.delete_alerts_for_video(_database_path(), int(active_video["id"]))
    return jsonify(_status_payload())

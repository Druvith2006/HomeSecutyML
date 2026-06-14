from pathlib import Path

from flask import Flask, send_from_directory

from .config import Config
from .db import close_db, init_database
from .repositories import roi as roi_repository
from .repositories import videos as video_repository
from .routes.api import api_bp
from .routes.pages import pages_bp
from .services.detection_engine import DetectionEngine


def create_app(config_object: type[Config] = Config) -> Flask:
    base_dir = Path(config_object.BASE_DIR)
    app = Flask(
        __name__,
        instance_relative_config=False,
        template_folder=str(base_dir / "templates"),
        static_folder=str(base_dir / "static"),
        static_url_path="/static",
    )
    app.config.from_object(config_object)

    for key in ("DATA_DIR", "DATABASE_DIR", "UPLOAD_DIR", "ALERT_DIR"):
        Path(app.config[key]).mkdir(parents=True, exist_ok=True)

    init_database(Path(app.config["DATABASE_PATH"]))

    app.extensions["detection_engine"] = DetectionEngine(
        database_path=Path(app.config["DATABASE_PATH"]),
        alert_dir=Path(app.config["ALERT_DIR"]),
        stream_width=int(app.config["STREAM_WIDTH"]),
        jpeg_quality=int(app.config["JPEG_QUALITY"]),
        target_fps=float(app.config["TARGET_FPS"]),
        alert_cooldown_seconds=float(app.config["ALERT_COOLDOWN_SECONDS"]),
        motion_min_area=int(app.config["MOTION_MIN_AREA"]),
        loop_video=bool(app.config["LOOP_VIDEO"]),
        telegram_enabled=bool(app.config.get("TELEGRAM_ENABLED", False)),
        telegram_token=str(app.config.get("TELEGRAM_TOKEN", "")),
        telegram_chat_id=str(app.config.get("TELEGRAM_CHAT_ID", "")),
        whatsapp_enabled=bool(app.config.get("WHATSAPP_ENABLED", False)),
        whatsapp_phone=str(app.config.get("WHATSAPP_PHONE", "")),
        whatsapp_api_key=str(app.config.get("WHATSAPP_API_KEY", "")),
    )

    active_video = video_repository.get_active_video(Path(app.config["DATABASE_PATH"]))
    if active_video:
        app.extensions["detection_engine"].reset_for_video(active_video)
        roi_points = roi_repository.get_roi_points(
            Path(app.config["DATABASE_PATH"]),
            int(active_video["id"]),
        )
        if roi_points:
            app.extensions["detection_engine"].update_roi_state(roi_points)

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp, url_prefix="/api")
    app.teardown_appcontext(close_db)

    @app.route("/media/uploads/<path:filename>")
    def uploaded_media(filename: str):
        return send_from_directory(app.config["UPLOAD_DIR"], filename, as_attachment=False, max_age=0)

    @app.route("/media/alerts/<path:filename>")
    def alert_media(filename: str):
        return send_from_directory(app.config["ALERT_DIR"], filename, as_attachment=False, max_age=0)

    return app

import os
from pathlib import Path

# Load environment variables from .env file if available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


class Config:
    BASE_DIR = Path(__file__).resolve().parent.parent
    APP_NAME = "SECUREVISION AI"
    SECRET_KEY = os.environ.get("HOME_SECURITY_SECRET", "home-security-dev-key")
    MAX_CONTENT_LENGTH = 1024 * 1024 * 1024

    DATA_DIR = BASE_DIR / "data"
    DATABASE_DIR = DATA_DIR / "sqlite"
    DATABASE_PATH = DATABASE_DIR / "homesecurity.db"
    UPLOAD_DIR = DATA_DIR / "uploads"
    ALERT_DIR = DATA_DIR / "alerts"

    ALLOWED_VIDEO_EXTENSIONS = {
        ".mp4",
        ".avi",
        ".mov",
        ".mkv",
        ".webm",
        ".m4v",
    }

    STREAM_WIDTH = 960
    JPEG_QUALITY = 82
    TARGET_FPS = 12.0
    ALERT_COOLDOWN_SECONDS = 5
    MOTION_MIN_AREA = 1600
    LOOP_VIDEO = True

    # Notification configuration
    TELEGRAM_ENABLED = os.environ.get("TELEGRAM_ENABLED", "false").lower() == "true"
    TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
    TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

    WHATSAPP_ENABLED = os.environ.get("WHATSAPP_ENABLED", "false").lower() == "true"
    WHATSAPP_PHONE = os.environ.get("WHATSAPP_PHONE", "")
    WHATSAPP_API_KEY = os.environ.get("WHATSAPP_API_KEY", "")


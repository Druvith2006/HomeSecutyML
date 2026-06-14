import logging
from pathlib import Path
import time
import requests

logger = logging.getLogger(__name__)


def send_telegram_notification(token: str, chat_id: str, message: str, photo_path: str | Path | None = None) -> bool:
    """Send an alert message (with optional photo snapshot) to a Telegram chat/channel."""
    print(f"[Telegram Notification] Triggered. photo_path={photo_path}")
    if not token or not chat_id:
        logger.warning("Telegram notification skipped: Token or Chat ID not configured.")
        print("[Telegram Notification] Skipped: Token or Chat ID not configured.")
        return False

    if photo_path:
        photo_path_obj = Path(photo_path)
        
        # Wait up to 2 seconds for the file to exist and be written fully
        file_ready = False
        for i in range(20):
            if photo_path_obj.exists() and photo_path_obj.stat().st_size > 0:
                file_ready = True
                break
            time.sleep(0.1)
            
        if file_ready:
            url = f"https://api.telegram.org/bot{token}/sendPhoto"
            payload = {
                "chat_id": chat_id,
                "caption": message,
                "parse_mode": "HTML",
            }
            try:
                print(f"[Telegram Notification] Sending photo file: {photo_path_obj}")
                with open(photo_path_obj, "rb") as photo_file:
                    files = {"photo": photo_file}
                    response = requests.post(url, data=payload, files=files, timeout=15)
                print(f"[Telegram Notification] sendPhoto response code: {response.status_code}, body: {response.text}")
                if response.status_code == 200:
                    logger.info("Telegram photo alert sent successfully.")
                    return True
                else:
                    logger.error(f"Failed to send Telegram photo alert: Status {response.status_code}, Response: {response.text}. Falling back to text message.")
                    print("[Telegram Notification] Photo send failed. Falling back to text-only message.")
            except Exception as e:
                logger.error(f"Error sending Telegram photo notification: {e}. Falling back to text message.")
                print(f"[Telegram Notification] Exception during photo send: {e}. Falling back to text-only message.")
        else:
            print(f"[Telegram Notification] Photo file {photo_path_obj} does not exist or is empty. Falling back to text-only message.")

    print("[Telegram Notification] Sending text-only message...")
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML",
    }

    try:
        response = requests.post(url, data=payload, timeout=10)
        print(f"[Telegram Notification] sendMessage response code: {response.status_code}")
        if response.status_code == 200:
            logger.info("Telegram alert sent successfully.")
            return True
        else:
            logger.error(f"Failed to send Telegram alert: Status {response.status_code}, Response: {response.text}")
            return False
    except Exception as e:
        logger.error(f"Error sending Telegram notification: {e}")
        print(f"[Telegram Notification] Exception during text send: {e}")
        return False


def send_whatsapp_notification(phone: str, apikey: str, message: str) -> bool:
    """Send an alert message to WhatsApp via CallMeBot."""
    if not phone or not apikey:
        logger.warning("WhatsApp notification skipped: Phone or API key not configured.")
        return False

    # CallMeBot WhatsApp API
    url = "https://api.callmebot.com/whatsapp.php"
    params = {
        "phone": phone,
        "text": message,
        "apikey": apikey,
    }

    try:
        # CallMeBot uses HTTP GET requests
        response = requests.get(url, params=params, timeout=12)
        if response.status_code == 200:
            logger.info("WhatsApp alert sent successfully.")
            return True
        else:
            logger.error(f"Failed to send WhatsApp alert: Status {response.status_code}, Response: {response.text}")
            return False
    except Exception as e:
        logger.error(f"Error sending WhatsApp notification: {e}")
        return False

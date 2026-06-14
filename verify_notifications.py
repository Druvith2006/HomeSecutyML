import sys
from homesecurity.services.notifications import send_telegram_notification, send_whatsapp_notification

print("[OK] Imports successful!")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python verify_notifications.py telegram <token> <chat_id>")
        print("  python verify_notifications.py whatsapp <phone> <apikey>")
        sys.exit(0)

    mode = sys.argv[1].lower()
    if mode == "telegram":
        if len(sys.argv) < 4:
            print("Error: Missing token or chat_id")
            sys.exit(1)
        token = sys.argv[2]
        chat_id = sys.argv[3]
        photo_path = sys.argv[4] if len(sys.argv) > 4 else None
        if photo_path:
            print(f"Sending test Telegram alert with photo {photo_path} to {chat_id}...")
        else:
            print(f"Sending test Telegram alert to {chat_id}...")
        res = send_telegram_notification(token, chat_id, "🔔 <b>Test Alert</b> from HomeSecurity Verification Script!", photo_path)
        print(f"Result: {res}")
    elif mode == "whatsapp":
        if len(sys.argv) < 4:
            print("Error: Missing phone or apikey")
            sys.exit(1)
        phone = sys.argv[2]
        apikey = sys.argv[3]
        print(f"Sending test WhatsApp alert to {phone}...")
        res = send_whatsapp_notification(phone, apikey, "🔔 *Test Alert* from HomeSecurity Verification Script!")
        print(f"Result: {res}")
    else:
        print(f"Unknown mode: {mode}")

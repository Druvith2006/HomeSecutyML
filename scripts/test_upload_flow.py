"""Quick smoke test for upload + detection API (run while Flask is up)."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
import requests

BASE = "http://127.0.0.1:5000"
ROOT = Path(__file__).resolve().parents[1]


def make_sample_mp4(path: Path) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (640, 360))
    for i in range(20):
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        cv2.putText(frame, f"frame {i}", (180, 180), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 220, 255), 2)
        writer.write(frame)
    writer.release()


def main() -> int:
    sample = Path(tempfile.gettempdir()) / "securevision_test.mp4"
    make_sample_mp4(sample)

    try:
        with sample.open("rb") as handle:
            upload = requests.post(f"{BASE}/upload", files={"video": handle}, timeout=120)
        print("upload:", upload.status_code, upload.text[:200])
        if upload.status_code != 200:
            return 1

        payload = upload.json()
        preview = requests.get(f"{BASE}{payload['preview_url']}", stream=True, timeout=30)
        print("preview:", preview.status_code, preview.headers.get("Content-Type"))

        roi = requests.post(
            f"{BASE}/set_roi",
            json={
                "points": [[100, 100], [500, 100], [500, 300], [100, 300]],
                "display_width": 640,
                "display_height": 360,
            },
            timeout=30,
        )
        print("roi:", roi.status_code, roi.text[:120])

        start = requests.post(f"{BASE}/start_detection", timeout=30)
        print("start:", start.status_code, start.text[:120])

        status = requests.get(f"{BASE}/api/status", timeout=10)
        print("status:", status.status_code, status.text[:200])

        feed = requests.get(f"{BASE}/video_feed", stream=True, timeout=15)
        chunk = next(feed.iter_content(chunk_size=4096), b"")
        print("feed:", feed.status_code, "bytes", len(chunk))

        stop = requests.post(f"{BASE}/stop_detection", timeout=30)
        print("stop:", stop.status_code)
        return 0 if upload.ok and preview.ok and start.ok else 1
    except requests.RequestException as exc:
        print("ERROR:", exc)
        print("Start Flask first: .venv\\Scripts\\python.exe app.py")
        return 1
    finally:
        sample.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())

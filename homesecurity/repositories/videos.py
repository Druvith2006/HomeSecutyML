from datetime import datetime, timezone
from pathlib import Path

from ..db import connect_db


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row_to_dict(row):
    return dict(row) if row is not None else None


def activate_video(
    database_path: str | Path,
    *,
    original_name: str,
    stored_name: str,
    file_path: str,
    width: int,
    height: int,
    fps: float,
    duration: float,
):
    uploaded_at = _utc_now()

    with connect_db(database_path) as connection:
        connection.execute("UPDATE videos SET is_active = 0")
        cursor = connection.execute(
            """
            INSERT INTO videos (
                original_name,
                stored_name,
                file_path,
                width,
                height,
                fps,
                duration,
                uploaded_at,
                is_active
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                original_name,
                stored_name,
                file_path,
                width,
                height,
                fps,
                duration,
                uploaded_at,
            ),
        )
        connection.commit()
        row = connection.execute(
            "SELECT * FROM videos WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return _row_to_dict(row)


def get_active_video(database_path: str | Path):
    with connect_db(database_path) as connection:
        row = connection.execute(
            "SELECT * FROM videos WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return _row_to_dict(row)


def get_video(database_path: str | Path, video_id: int):
    with connect_db(database_path) as connection:
        row = connection.execute(
            "SELECT * FROM videos WHERE id = ?",
            (video_id,),
        ).fetchone()
        return _row_to_dict(row)

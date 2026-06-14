from datetime import datetime, timezone
from pathlib import Path

from ..db import connect_db


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row_to_dict(row):
    return dict(row) if row is not None else None


def create_alert(
    database_path: str | Path,
    *,
    video_id: int,
    snapshot_name: str,
    frame_index: int,
    intruder_count: int,
    note: str | None = None,
):
    detected_at = _utc_now()

    with connect_db(database_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO alerts (
                video_id,
                snapshot_name,
                frame_index,
                intruder_count,
                detected_at,
                note
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                video_id,
                snapshot_name,
                frame_index,
                intruder_count,
                detected_at,
                note,
            ),
        )
        connection.commit()
        row = connection.execute(
            "SELECT * FROM alerts WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return _row_to_dict(row)


def list_alerts(
    database_path: str | Path,
    *,
    video_id: int | None = None,
    limit: int = 20,
):
    query = "SELECT * FROM alerts"
    params: tuple[object, ...] = ()

    if video_id is not None:
        query += " WHERE video_id = ?"
        params = (video_id,)

    query += " ORDER BY detected_at DESC LIMIT ?"
    params = params + (limit,)

    with connect_db(database_path) as connection:
        rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]


def delete_alerts_for_video(database_path: str | Path, video_id: int) -> None:
    with connect_db(database_path) as connection:
        connection.execute("DELETE FROM alerts WHERE video_id = ?", (video_id,))
        connection.commit()

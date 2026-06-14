import json
from datetime import datetime, timezone
from pathlib import Path

from ..db import connect_db


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save_roi(database_path: str | Path, video_id: int, points: list[list[int]]):
    timestamp = _utc_now()
    serialized = json.dumps(points)

    with connect_db(database_path) as connection:
        connection.execute(
            """
            INSERT INTO roi_zones (video_id, points_json, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(video_id) DO UPDATE SET
                points_json = excluded.points_json,
                updated_at = excluded.updated_at
            """,
            (video_id, serialized, timestamp, timestamp),
        )
        connection.commit()

    return {
        "video_id": video_id,
        "points": points,
        "updated_at": timestamp,
    }


def get_roi_points(database_path: str | Path, video_id: int) -> list[list[int]]:
    with connect_db(database_path) as connection:
        row = connection.execute(
            "SELECT points_json FROM roi_zones WHERE video_id = ?",
            (video_id,),
        ).fetchone()

    if row is None:
        return []

    try:
        payload = json.loads(row["points_json"])
    except json.JSONDecodeError:
        return []

    if not isinstance(payload, list):
        return []

    points: list[list[int]] = []
    for point in payload:
        if isinstance(point, list) and len(point) == 2:
            points.append([int(point[0]), int(point[1])])
    return points


def clear_roi(database_path: str | Path, video_id: int) -> None:
    with connect_db(database_path) as connection:
        connection.execute("DELETE FROM roi_zones WHERE video_id = ?", (video_id,))
        connection.commit()

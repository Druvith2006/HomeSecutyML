import sqlite3
from pathlib import Path

from flask import current_app, g


def connect_db(database_path: str | Path) -> sqlite3.Connection:
    connection = sqlite3.connect(
        str(database_path),
        detect_types=sqlite3.PARSE_DECLTYPES,
        check_same_thread=False,
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect_db(Path(current_app.config["DATABASE_PATH"]))
    return g.db


def close_db(_error: BaseException | None = None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_database(database_path: str | Path) -> None:
    db_path = Path(database_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")

    with connect_db(db_path) as connection:
        connection.executescript(schema)
        connection.commit()

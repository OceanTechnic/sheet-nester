from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import ARTIFACTS_DIR, DATA_DIR, DB_PATH, DXF_DIR


def _dict_factory(cursor: sqlite3.Cursor, row: tuple[object, ...]) -> dict[str, object]:
    return {column[0]: row[index] for index, column in enumerate(cursor.description)}


def ensure_storage() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    DXF_DIR.mkdir(exist_ok=True)
    ARTIFACTS_DIR.mkdir(exist_ok=True)


def connect() -> sqlite3.Connection:
    ensure_storage()
    connection = sqlite3.connect(DB_PATH, check_same_thread=False)
    connection.row_factory = _dict_factory
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def db_cursor(commit: bool = False) -> Iterator[sqlite3.Cursor]:
    connection = connect()
    cursor = connection.cursor()
    try:
        yield cursor
        if commit:
            connection.commit()
    finally:
        cursor.close()
        connection.close()


def init_db() -> None:
    ensure_storage()
    with db_cursor(commit=True) as cursor:
        cursor.executescript(
            """
            CREATE TABLE IF NOT EXISTS parts (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                material TEXT NOT NULL,
                thickness REAL NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                dxf_file_name TEXT NOT NULL,
                dxf_relative_path TEXT NOT NULL,
                svg_preview_path TEXT,
                area REAL,
                width REAL,
                height REAL,
                quantity INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sheets (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                material TEXT NOT NULL,
                thickness REAL NOT NULL,
                width REAL NOT NULL,
                height REAL NOT NULL,
                cost REAL NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                message TEXT,
                progress_percent REAL NOT NULL DEFAULT 0,
                progress_current INTEGER NOT NULL DEFAULT 0,
                progress_total INTEGER NOT NULL DEFAULT 0,
                sheet_id TEXT NOT NULL,
                sheet_snapshot TEXT NOT NULL,
                metrics_json TEXT,
                result_json TEXT,
                svg_preview_path TEXT,
                dxf_output_path TEXT,
                error_text TEXT,
                created_at TEXT NOT NULL,
                started_at TEXT,
                finished_at TEXT,
                FOREIGN KEY (sheet_id) REFERENCES sheets(id)
            );

            CREATE TABLE IF NOT EXISTS job_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                part_id TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE,
                FOREIGN KEY (part_id) REFERENCES parts(id)
            );
            """
        )
        columns = {
            row["name"] if isinstance(row, dict) else row[1]
            for row in cursor.execute("PRAGMA table_info(jobs)").fetchall()
        }
        for statement, column_name in (
            ("ALTER TABLE jobs ADD COLUMN progress_percent REAL NOT NULL DEFAULT 0", "progress_percent"),
            ("ALTER TABLE jobs ADD COLUMN progress_current INTEGER NOT NULL DEFAULT 0", "progress_current"),
            ("ALTER TABLE jobs ADD COLUMN progress_total INTEGER NOT NULL DEFAULT 0", "progress_total"),
        ):
            if column_name not in columns:
                cursor.execute(statement)


def fetch_one(query: str, params: tuple[object, ...] = ()) -> dict[str, object] | None:
    with db_cursor() as cursor:
        cursor.execute(query, params)
        return cursor.fetchone()


def fetch_all(query: str, params: tuple[object, ...] = ()) -> list[dict[str, object]]:
    with db_cursor() as cursor:
        cursor.execute(query, params)
        return list(cursor.fetchall())


def execute(query: str, params: tuple[object, ...] = ()) -> None:
    with db_cursor(commit=True) as cursor:
        cursor.execute(query, params)


def execute_many(query: str, params: list[tuple[object, ...]]) -> None:
    with db_cursor(commit=True) as cursor:
        cursor.executemany(query, params)


def dumps_json(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False)


def remove_file_if_exists(path: Path) -> None:
    if path.exists():
        path.unlink()

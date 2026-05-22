from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Union

from .config import get_db_path
from .schema import (
    ALL_FIELDS,
    CREATE_PRESCRIPTIONS_TABLE_SQL,
    PRESCRIPTION_FIELDS,
    select_prescription_fields,
    validate_required_prescription_fields,
)


DbPath = Union[str, Path]
PrescriptionRecord = Dict[str, Any]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _resolve_db_path(db_path: Optional[DbPath] = None) -> Path:
    return get_db_path(db_path)


def _connect(db_path: Optional[DbPath] = None) -> sqlite3.Connection:
    path = _resolve_db_path(db_path)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


def _row_to_dict(row: sqlite3.Row) -> PrescriptionRecord:
    return {field: row[field] for field in ALL_FIELDS}


def init_db(db_path: Optional[DbPath] = None) -> Path:
    """Create the SQLite database and prescriptions table if needed."""
    path = _resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _connect(path) as connection:
        connection.execute(CREATE_PRESCRIPTIONS_TABLE_SQL)
        connection.commit()
    return path


def list_prescriptions(db_path: Optional[DbPath] = None) -> List[PrescriptionRecord]:
    init_db(db_path)
    fields = ", ".join(ALL_FIELDS)
    with _connect(db_path) as connection:
        rows = connection.execute(
            f"SELECT {fields} FROM prescriptions ORDER BY id ASC"
        ).fetchall()
    return [_row_to_dict(row) for row in rows]


def get_prescription(
    prescription_id: int, db_path: Optional[DbPath] = None
) -> Optional[PrescriptionRecord]:
    init_db(db_path)
    fields = ", ".join(ALL_FIELDS)
    with _connect(db_path) as connection:
        row = connection.execute(
            f"SELECT {fields} FROM prescriptions WHERE id = ?",
            (prescription_id,),
        ).fetchone()
    if row is None:
        return None
    return _row_to_dict(row)


def create_prescription(
    prescription: Optional[Mapping[str, Any]] = None,
    *,
    db_path: Optional[DbPath] = None,
    **fields: Any,
) -> PrescriptionRecord:
    """Insert a prescription and return the created record as a plain dict."""
    values: Dict[str, Any] = dict(prescription or {})
    values.update(fields)
    payload = validate_required_prescription_fields(values)
    now = _utc_now()

    init_db(db_path)
    columns = (*PRESCRIPTION_FIELDS, "created_at", "updated_at")
    placeholders = ", ".join("?" for _ in columns)
    with _connect(db_path) as connection:
        cursor = connection.execute(
            f"INSERT INTO prescriptions ({', '.join(columns)}) VALUES ({placeholders})",
            (*[payload[field] for field in PRESCRIPTION_FIELDS], now, now),
        )
        connection.commit()
        prescription_id = int(cursor.lastrowid)

    created = get_prescription(prescription_id, db_path)
    if created is None:
        raise RuntimeError("Created prescription could not be loaded")
    return created


def update_prescription(
    prescription_id: int,
    updates: Optional[Mapping[str, Any]] = None,
    *,
    db_path: Optional[DbPath] = None,
    **fields: Any,
) -> Optional[PrescriptionRecord]:
    """Partially update a prescription and return the updated record."""
    values: Dict[str, Any] = dict(updates or {})
    values.update(fields)
    payload = select_prescription_fields(values)

    existing = get_prescription(prescription_id, db_path)
    if existing is None:
        return None
    if not payload:
        return existing

    assignments = ", ".join(f"{field} = ?" for field in payload)
    now = _utc_now()
    parameters = [payload[field] for field in payload]
    parameters.extend([now, prescription_id])

    with _connect(db_path) as connection:
        connection.execute(
            f"UPDATE prescriptions SET {assignments}, updated_at = ? WHERE id = ?",
            parameters,
        )
        connection.commit()

    return get_prescription(prescription_id, db_path)


def delete_prescription(
    prescription_id: int, db_path: Optional[DbPath] = None
) -> bool:
    init_db(db_path)
    with _connect(db_path) as connection:
        cursor = connection.execute(
            "DELETE FROM prescriptions WHERE id = ?",
            (prescription_id,),
        )
        connection.commit()
    return cursor.rowcount > 0

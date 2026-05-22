from __future__ import annotations

from typing import Any, Dict, Mapping


TABLE_NAME = "prescriptions"

PRESCRIPTION_FIELDS = (
    "patient_name",
    "clinic_name",
    "product_name",
    "prescription_datetime",
)

TIMESTAMP_FIELDS = ("created_at", "updated_at")
ALL_FIELDS = ("id", *PRESCRIPTION_FIELDS, *TIMESTAMP_FIELDS)

CREATE_PRESCRIPTIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS prescriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_name TEXT NOT NULL,
    clinic_name TEXT NOT NULL,
    product_name TEXT NOT NULL,
    prescription_datetime TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
)
"""


def select_prescription_fields(values: Mapping[str, Any]) -> Dict[str, str]:
    """Return only prescription fields as strings, rejecting unknown keys."""
    unknown_fields = sorted(set(values) - set(PRESCRIPTION_FIELDS))
    if unknown_fields:
        joined = ", ".join(unknown_fields)
        raise ValueError(f"Unknown prescription field(s): {joined}")

    selected: Dict[str, str] = {}
    for field in PRESCRIPTION_FIELDS:
        if field in values:
            value = values[field]
            if value is None:
                raise ValueError(f"{field} cannot be None")
            selected[field] = str(value)
    return selected


def validate_required_prescription_fields(values: Mapping[str, Any]) -> Dict[str, str]:
    selected = select_prescription_fields(values)
    missing_fields = [field for field in PRESCRIPTION_FIELDS if not selected.get(field)]
    if missing_fields:
        joined = ", ".join(missing_fields)
        raise ValueError(f"Missing required prescription field(s): {joined}")
    return selected

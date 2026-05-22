from __future__ import annotations

import sqlite3

import pytest

from prescription_ocr.db import (
    create_prescription,
    delete_prescription,
    get_prescription,
    init_db,
    list_prescriptions,
    update_prescription,
)


def sample_prescription(**overrides):
    values = {
        "patient_name": "Jane Chen",
        "clinic_name": "Taipei Family Clinic",
        "product_name": "Amoxicillin",
        "prescription_datetime": "2026-05-22T09:30:00+08:00",
    }
    values.update(overrides)
    return values


def test_init_db_creates_prescriptions_table(tmp_path):
    db_path = tmp_path / "prescriptions.sqlite3"

    resolved_path = init_db(db_path)

    assert resolved_path == db_path.resolve()
    with sqlite3.connect(db_path) as connection:
        columns = connection.execute("PRAGMA table_info(prescriptions)").fetchall()

    column_names = [column[1] for column in columns]
    assert column_names == [
        "id",
        "patient_name",
        "clinic_name",
        "product_name",
        "prescription_datetime",
        "created_at",
        "updated_at",
    ]


def test_create_and_get_prescription(tmp_path):
    db_path = tmp_path / "prescriptions.sqlite3"
    payload = sample_prescription()

    created = create_prescription(payload, db_path=db_path)
    loaded = get_prescription(created["id"], db_path)

    assert created["id"] == 1
    assert loaded == created
    for field, value in payload.items():
        assert created[field] == value
    assert created["created_at"]
    assert created["updated_at"]


def test_list_prescriptions_returns_created_records_in_id_order(tmp_path):
    db_path = tmp_path / "prescriptions.sqlite3"
    first = create_prescription(
        sample_prescription(patient_name="First Patient"), db_path=db_path
    )
    second = create_prescription(
        sample_prescription(patient_name="Second Patient"), db_path=db_path
    )

    records = list_prescriptions(db_path)

    assert records == [first, second]


def test_update_prescription_allows_partial_updates(tmp_path):
    db_path = tmp_path / "prescriptions.sqlite3"
    created = create_prescription(sample_prescription(), db_path=db_path)

    updated = update_prescription(
        created["id"],
        {"product_name": "Ibuprofen"},
        db_path=db_path,
    )

    assert updated is not None
    assert updated["id"] == created["id"]
    assert updated["product_name"] == "Ibuprofen"
    assert updated["patient_name"] == created["patient_name"]
    assert updated["clinic_name"] == created["clinic_name"]
    assert updated["prescription_datetime"] == created["prescription_datetime"]
    assert updated["created_at"] == created["created_at"]
    assert updated["updated_at"] >= created["updated_at"]


def test_delete_prescription_removes_record(tmp_path):
    db_path = tmp_path / "prescriptions.sqlite3"
    created = create_prescription(sample_prescription(), db_path=db_path)

    assert delete_prescription(created["id"], db_path) is True
    assert get_prescription(created["id"], db_path) is None
    assert list_prescriptions(db_path) == []


def test_not_found_behavior_uses_none_or_false(tmp_path):
    db_path = tmp_path / "prescriptions.sqlite3"

    assert get_prescription(404, db_path) is None
    assert update_prescription(404, {"patient_name": "No One"}, db_path=db_path) is None
    assert delete_prescription(404, db_path) is False


def test_create_rejects_missing_required_fields(tmp_path):
    db_path = tmp_path / "prescriptions.sqlite3"

    with pytest.raises(ValueError, match="Missing required"):
        create_prescription({"patient_name": "Jane Chen"}, db_path=db_path)

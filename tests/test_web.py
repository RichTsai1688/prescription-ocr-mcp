from __future__ import annotations

from fastapi.testclient import TestClient

from prescription_ocr import web


def _client(monkeypatch):
    store = {
        "next_id": 2,
        "records": [
            {
                "id": 1,
                "patient_name": "王小明",
                "clinic_name": "安心診所",
                "product_name": "人工淚液",
                "prescription_datetime": "2026-05-22 09:30",
            }
        ],
    }

    def list_prescriptions():
        return list(store["records"])

    def create_prescription(payload):
        record = {"id": store["next_id"], **payload}
        store["next_id"] += 1
        store["records"].append(record)
        return record

    def update_prescription(prescription_id, payload):
        for index, record in enumerate(store["records"]):
            if record["id"] == prescription_id:
                updated = {**record, **payload}
                store["records"][index] = updated
                return updated
        return None

    def delete_prescription(prescription_id):
        before = len(store["records"])
        store["records"] = [
            record for record in store["records"] if record["id"] != prescription_id
        ]
        return len(store["records"]) < before

    def get_prescription(prescription_id):
        for record in store["records"]:
            if record["id"] == prescription_id:
                return record
        return None

    monkeypatch.setattr(web, "init_db", lambda: None)
    monkeypatch.setattr(web, "list_prescriptions", list_prescriptions)
    monkeypatch.setattr(web, "create_prescription", create_prescription)
    monkeypatch.setattr(web, "update_prescription", update_prescription)
    monkeypatch.setattr(web, "delete_prescription", delete_prescription)
    monkeypatch.setattr(web, "get_prescription", get_prescription)
    return TestClient(web.app), store


def test_index_serves_static_app(monkeypatch):
    client, _store = _client(monkeypatch)

    response = client.get("/")

    assert response.status_code == 200
    assert "處方簽 OCR" in response.text
    assert "上傳辨識" in response.text


def test_prescription_crud(monkeypatch):
    client, _store = _client(monkeypatch)

    list_response = client.get("/api/prescriptions")
    assert list_response.status_code == 200
    assert list_response.json()[0]["patient_name"] == "王小明"

    create_response = client.post(
        "/api/prescriptions",
        json={
            "patient_name": "陳美麗",
            "clinic_name": "健康診所",
            "product_name": "眼藥水",
            "prescription_datetime": "2026-05-22 10:00",
        },
    )
    assert create_response.status_code == 201
    created = create_response.json()
    assert created["id"] == 2
    assert created["clinic_name"] == "健康診所"

    update_response = client.put(
        "/api/prescriptions/2",
        json={
            "patient_name": "陳美麗",
            "clinic_name": "健康診所",
            "product_name": "抗生素",
            "prescription_datetime": "2026-05-22 11:00",
        },
    )
    assert update_response.status_code == 200
    assert update_response.json()["product_name"] == "抗生素"

    delete_response = client.delete("/api/prescriptions/2")
    assert delete_response.status_code == 204
    remaining = client.get("/api/prescriptions").json()
    assert [record["id"] for record in remaining] == [1]

    missing_delete_response = client.delete("/api/prescriptions/404")
    assert missing_delete_response.status_code == 404


def test_ocr_upload(monkeypatch):
    client, _store = _client(monkeypatch)

    monkeypatch.setattr(
        web,
        "_perform_ocr",
        lambda image_bytes, filename: {
            "patient_name": "林大華",
            "clinic_name": "明亮眼科",
            "product_name": "保濕凝膠",
            "prescription_datetime": "2026-05-22 12:30",
        },
    )

    response = client.post(
        "/api/ocr",
        files={"file": ("rx.jpg", b"fake image bytes", "image/jpeg")},
    )

    assert response.status_code == 200
    assert response.json() == {
        "patient_name": "林大華",
        "clinic_name": "明亮眼科",
        "product_name": "保濕凝膠",
        "prescription_datetime": "2026-05-22 12:30",
    }

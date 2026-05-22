from __future__ import annotations

import inspect
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Callable

import uvicorn
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from prescription_ocr.config import DEFAULT_HOST, DEFAULT_PORT


PACKAGE_ROOT = Path(__file__).resolve().parent
STATIC_ROOT = PACKAGE_ROOT / "static"

FIELD_NAMES = (
    "patient_name",
    "clinic_name",
    "product_name",
    "prescription_datetime",
)


def _missing_dependency(name: str) -> Callable[..., Any]:
    def _raise(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError(f"prescription_ocr.{name} is not available yet")

    return _raise


try:
    from prescription_ocr.db import (  # type: ignore[import-not-found]
        create_prescription,
        delete_prescription,
        get_prescription,
        init_db,
        list_prescriptions,
        update_prescription,
    )
except ImportError:
    init_db = _missing_dependency("db")
    list_prescriptions = _missing_dependency("db")
    create_prescription = _missing_dependency("db")
    update_prescription = _missing_dependency("db")
    delete_prescription = _missing_dependency("db")
    get_prescription = _missing_dependency("db")


try:
    from prescription_ocr import ocr as ocr_module  # type: ignore[import-not-found]
except ImportError:
    ocr_module = None


class PrescriptionPayload(BaseModel):
    patient_name: str = ""
    clinic_name: str = ""
    product_name: str = ""
    prescription_datetime: str = ""


def _fields_from_payload(payload: PrescriptionPayload | dict[str, Any]) -> dict[str, str]:
    if isinstance(payload, PrescriptionPayload):
        raw = payload.model_dump() if hasattr(payload, "model_dump") else payload.dict()
    else:
        raw = payload
    return {field: str(raw.get(field) or "").strip() for field in FIELD_NAMES}


def _normalize_prescription(record: Any) -> dict[str, Any]:
    if hasattr(record, "model_dump"):
        record = record.model_dump()
    elif hasattr(record, "_asdict"):
        record = record._asdict()
    elif not isinstance(record, dict):
        record = {
            key: getattr(record, key)
            for key in ("id", *FIELD_NAMES)
            if hasattr(record, key)
        }

    normalized = dict(record)
    for field in FIELD_NAMES:
        normalized[field] = str(normalized.get(field) or "")
    return normalized


def _call_data_function(
    func: Callable[..., Any],
    payload: dict[str, str] | None = None,
    prescription_id: int | None = None,
) -> Any:
    try:
        if payload is None and prescription_id is None:
            return func()
        if payload is None:
            return func(prescription_id)
        if prescription_id is None:
            return func(payload)
        return func(prescription_id, payload)
    except TypeError as original_error:
        # Keep this small compatibility shim while DB work is landing in parallel.
        try:
            signature = inspect.signature(func)
        except (TypeError, ValueError):
            raise original_error

        names = list(signature.parameters)
        if payload is not None and prescription_id is None:
            try:
                return func(**payload)
            except TypeError:
                raise original_error
        if payload is not None and prescription_id is not None:
            if names and names[0] in {"id", "prescription_id"}:
                kwargs = {names[0]: prescription_id, **payload}
            else:
                kwargs = {"prescription_id": prescription_id, **payload}
            try:
                return func(**kwargs)
            except TypeError:
                raise original_error
        raise original_error


def _resolve_ocr_function() -> Callable[..., Any]:
    if ocr_module is None:
        raise RuntimeError("prescription_ocr.ocr is not available yet")

    for name in (
        "ocr_prescription",
        "extract_prescription_fields",
        "recognize_prescription",
        "ocr_image",
        "run_ocr",
    ):
        candidate = getattr(ocr_module, name, None)
        if callable(candidate):
            return candidate

    raise RuntimeError("prescription_ocr.ocr does not expose a callable OCR function")


def _perform_ocr(image_bytes: bytes, filename: str) -> dict[str, str]:
    ocr_function = _resolve_ocr_function()

    attempts = (
        lambda: ocr_function(image_bytes),
        lambda: ocr_function(image_bytes, filename=filename),
    )
    for attempt in attempts:
        try:
            result = attempt()
            return _fields_from_payload(result or {})
        except TypeError:
            continue

    suffix = Path(filename).suffix or ".jpg"
    with tempfile.NamedTemporaryFile(suffix=suffix) as temp_file:
        temp_file.write(image_bytes)
        temp_file.flush()
        result = ocr_function(temp_file.name)
    return _fields_from_payload(result or {})


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    try:
        init_db()
    except RuntimeError as exc:
        if "not available yet" in str(exc):
            yield
            return
        raise
    yield


app = FastAPI(title="處方簽 OCR", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_ROOT), name="static")

@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_ROOT / "index.html")


@app.get("/api/prescriptions")
def api_list_prescriptions() -> list[dict[str, Any]]:
    records = _call_data_function(list_prescriptions)
    return [_normalize_prescription(record) for record in records]


@app.post("/api/prescriptions", status_code=201)
def api_create_prescription(payload: PrescriptionPayload) -> dict[str, Any]:
    fields = _fields_from_payload(payload)
    record = _call_data_function(create_prescription, fields)
    return _normalize_prescription(record if record is not None else fields)


@app.put("/api/prescriptions/{prescription_id}")
def api_update_prescription(
    prescription_id: int,
    payload: PrescriptionPayload,
) -> dict[str, Any]:
    fields = _fields_from_payload(payload)
    record = _call_data_function(update_prescription, fields, prescription_id)
    if record is None:
        record = _call_data_function(get_prescription, prescription_id=prescription_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Prescription not found")
    return _normalize_prescription(record)


@app.delete("/api/prescriptions/{prescription_id}", status_code=204)
def api_delete_prescription(prescription_id: int) -> None:
    deleted = _call_data_function(delete_prescription, prescription_id=prescription_id)
    if deleted is False:
        raise HTTPException(status_code=404, detail="Prescription not found")


@app.post("/api/ocr")
async def api_ocr(file: UploadFile = File(...)) -> dict[str, str]:
    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="No file uploaded")
    try:
        return _perform_ocr(image_bytes, file.filename or "upload.jpg")
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def main() -> None:
    uvicorn.run("prescription_ocr.web:app", host=DEFAULT_HOST, port=DEFAULT_PORT)


if __name__ == "__main__":
    main()

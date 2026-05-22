from __future__ import annotations

import dataclasses
import datetime as dt
import importlib
import inspect
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from typing import Any, Callable, Mapping

from .config import DEFAULT_HOST, DEFAULT_PORT

try:
    from mcp.server.fastmcp import FastMCP
except ModuleNotFoundError as exc:  # pragma: no cover - depends on installed extras
    FastMCP = None  # type: ignore[assignment]
    _MCP_IMPORT_ERROR: BaseException | None = exc
except Exception as exc:  # pragma: no cover - defensive import guard
    FastMCP = None  # type: ignore[assignment]
    _MCP_IMPORT_ERROR = exc
else:
    _MCP_IMPORT_ERROR = None


ToolResult = dict[str, Any]


def _mcp_missing_message() -> str:
    return (
        "The Python 'mcp' package is required to run the prescription OCR MCP "
        "server. Install project dependencies with `python -m pip install -e .` "
        "or add `mcp>=1.9` to the active environment."
    )


def _load_module(module_name: str) -> Any:
    try:
        return importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        if exc.name == module_name:
            raise RuntimeError(
                f"Required module '{module_name}' is not available yet."
            ) from exc
        raise


def _load_db() -> Any:
    module = _load_module("prescription_ocr.db")
    _ensure_db_ready(module)
    return module


def _load_ocr() -> Any:
    return _load_module("prescription_ocr.ocr")


def _ensure_db_ready(db_module: Any) -> None:
    for name in (
        "init_db",
        "initialize_db",
        "ensure_db",
        "ensure_database",
        "create_tables",
    ):
        func = getattr(db_module, name, None)
        if callable(func):
            _call_supported(func, {})
            return


def _find_callable(module: Any, names: tuple[str, ...]) -> Callable[..., Any]:
    for name in names:
        func = getattr(module, name, None)
        if callable(func):
            return func
    module_name = getattr(module, "__name__", repr(module))
    raise RuntimeError(
        f"{module_name} must expose one of these callables: {', '.join(names)}"
    )


def _call_supported(func: Callable[..., Any], payload: Mapping[str, Any]) -> Any:
    signature = inspect.signature(func)
    params = signature.parameters
    call_payload = dict(payload)

    if "id" in call_payload and "id" not in params:
        for alternative in ("prescription_id", "record_id"):
            if alternative in params:
                call_payload[alternative] = call_payload.pop("id")
                break
    if "image_path" in call_payload and "image_path" not in params:
        for alternative in ("image", "file_path"):
            if alternative in params:
                call_payload[alternative] = call_payload.pop("image_path")
                break

    has_var_keyword = any(
        param.kind == inspect.Parameter.VAR_KEYWORD for param in params.values()
    )
    if not has_var_keyword:
        allowed = {
            name
            for name, param in params.items()
            if param.kind
            in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
        }
        call_payload = {
            key: value for key, value in call_payload.items() if key in allowed
        }

    return func(**call_payload)


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (dt.date, dt.datetime, dt.time)):
        return value.isoformat()
    if dataclasses.is_dataclass(value):
        return _jsonable(dataclasses.asdict(value))
    if hasattr(value, "model_dump"):
        return _jsonable(value.model_dump())
    if hasattr(value, "dict") and callable(value.dict):
        return _jsonable(value.dict())
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(item) for item in value]
    if hasattr(value, "__dict__"):
        public_attrs = {
            key: item
            for key, item in vars(value).items()
            if not key.startswith("_") and not callable(item)
        }
        return _jsonable(public_attrs)
    return str(value)


def _as_mapping(value: Any) -> dict[str, Any]:
    jsonable = _jsonable(value)
    if isinstance(jsonable, dict):
        return jsonable
    raise RuntimeError("OCR result is not a structured prescription mapping.")


def _extract_prescription_fields(result: Any) -> dict[str, Any]:
    data = _as_mapping(result)
    if isinstance(data.get("prescription"), dict):
        data = data["prescription"]

    fields = {
        "patient_name": data.get("patient_name") or data.get("patient"),
        "clinic_name": data.get("clinic_name") or data.get("clinic"),
        "product_name": data.get("product_name")
        or data.get("product")
        or data.get("medicine_name")
        or data.get("drug_name"),
        "prescription_datetime": data.get("prescription_datetime")
        or data.get("prescribed_at")
        or data.get("datetime")
        or data.get("date"),
    }
    missing = [key for key, value in fields.items() if value in (None, "")]
    if missing:
        raise RuntimeError(
            "Cannot save OCR result because these fields are missing: "
            + ", ".join(missing)
        )
    return fields


def _port_is_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.2)
        return sock.connect_ex((host, port)) == 0


def start_web_ui(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> ToolResult:
    """Start the local prescription OCR Web UI and return its URL."""
    port = int(port)
    url = f"http://{host}:{port}"

    if _port_is_open(host, port):
        return {"url": url, "already_running": True}

    if importlib.util.find_spec("prescription_ocr.web") is None:
        raise RuntimeError("Cannot start Web UI: module 'prescription_ocr.web' is missing.")

    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "prescription_ocr.web:app",
        "--host",
        host,
        "--port",
        str(port),
    ]
    process = subprocess.Popen(
        command,
        cwd=str(Path(__file__).resolve().parents[2]),
        env=os.environ.copy(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )

    time.sleep(0.5)
    if process.poll() is not None:
        raise RuntimeError(
            "Web UI process exited immediately with code "
            f"{process.returncode}: {' '.join(command)}"
        )

    return {"url": url, "pid": process.pid, "command": command}


def list_prescriptions() -> Any:
    """List prescriptions from the local database."""
    db_module = _load_db()
    func = _find_callable(
        db_module,
        ("list_prescriptions", "get_prescriptions", "all_prescriptions", "fetch_prescriptions"),
    )
    return _jsonable(_call_supported(func, {}))


def create_prescription(
    patient_name: str,
    clinic_name: str,
    product_name: str,
    prescription_datetime: str,
) -> Any:
    """Create a prescription record."""
    db_module = _load_db()
    func = _find_callable(
        db_module,
        ("create_prescription", "insert_prescription", "add_prescription"),
    )
    payload = {
        "patient_name": patient_name,
        "clinic_name": clinic_name,
        "product_name": product_name,
        "prescription_datetime": prescription_datetime,
    }
    return _jsonable(_call_supported(func, payload))


def update_prescription(
    id: int,
    patient_name: str | None = None,
    clinic_name: str | None = None,
    product_name: str | None = None,
    prescription_datetime: str | None = None,
) -> Any:
    """Update an existing prescription record."""
    db_module = _load_db()
    func = _find_callable(db_module, ("update_prescription", "edit_prescription"))
    payload = {
        "id": id,
        "patient_name": patient_name,
        "clinic_name": clinic_name,
        "product_name": product_name,
        "prescription_datetime": prescription_datetime,
    }
    payload = {key: value for key, value in payload.items() if value is not None}
    return _jsonable(_call_supported(func, payload))


def delete_prescription(id: int) -> Any:
    """Delete a prescription record."""
    db_module = _load_db()
    func = _find_callable(
        db_module,
        ("delete_prescription", "remove_prescription", "destroy_prescription"),
    )
    return _jsonable(_call_supported(func, {"id": id}))


def recognize_prescription_image(image_path: str, save: bool = False) -> ToolResult:
    """Recognize prescription fields from an image, optionally saving the result."""
    path = Path(image_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Image file does not exist: {path}")

    ocr_module = _load_ocr()
    func = _find_callable(
        ocr_module,
        (
            "recognize_prescription_image",
            "recognize_image",
            "extract_prescription",
            "ocr_prescription",
            "recognize_prescription",
        ),
    )
    recognized = _jsonable(_call_supported(func, {"image_path": str(path), "path": str(path)}))

    response: ToolResult = {"recognized": recognized}
    if save:
        saved = create_prescription(**_extract_prescription_fields(recognized))
        response["saved_prescription"] = saved
    return response


def _build_server() -> Any:
    if FastMCP is None:
        raise RuntimeError(_mcp_missing_message()) from _MCP_IMPORT_ERROR

    server = FastMCP("prescription-ocr-mcp")
    server.tool()(start_web_ui)
    server.tool()(list_prescriptions)
    server.tool()(create_prescription)
    server.tool()(update_prescription)
    server.tool()(delete_prescription)
    server.tool()(recognize_prescription_image)
    return server


def main() -> int:
    try:
        server = _build_server()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

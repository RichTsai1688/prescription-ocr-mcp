from __future__ import annotations

import base64
import json
import os
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError

from prescription_ocr.config import DEFAULT_OPENAI_MODEL


OCR_FIELDS = (
    "patient_name",
    "clinic_name",
    "product_name",
    "prescription_datetime",
)


class OCRError(RuntimeError):
    """Base class for prescription OCR failures."""


class MissingOpenAIAPIKeyError(OCRError):
    """Raised when no OpenAI API key is available."""


class InvalidImageError(OCRError):
    """Raised when the supplied OCR image cannot be read or validated."""


def extract_prescription_fields(
    image: str | os.PathLike[str] | bytes | bytearray,
    *,
    client: Any | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> dict[str, str]:
    """Extract shared prescription fields from an image using OpenAI Vision.

    ``image`` may be a filesystem path, raw image bytes, or a ``data:image/...``
    URL. The returned dictionary always contains patient_name, clinic_name,
    product_name, and prescription_datetime. Missing values are empty strings.
    """

    image_url = image_to_data_url(image)
    openai_client = client or _build_openai_client(api_key)
    response = openai_client.responses.create(
        model=model or os.getenv("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL,
        input=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": (
                            "Read this prescription image and extract only the "
                            "requested fields. Keep dates and times as "
                            "human-readable text exactly as they appear where "
                            "possible. If multiple product names are present, "
                            "return each name as a separate item in product_names."
                        ),
                    },
                    {
                        "type": "input_image",
                        "image_url": image_url,
                        "detail": "high",
                    },
                ],
            }
        ],
        text={
            "format": {
                "type": "json_schema",
                "name": "prescription_ocr_fields",
                "strict": True,
                "schema": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "patient_name": {"type": "string"},
                        "clinic_name": {"type": "string"},
                        "product_names": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "prescription_datetime": {"type": "string"},
                    },
                    "required": [
                        "patient_name",
                        "clinic_name",
                        "product_names",
                        "prescription_datetime",
                    ],
                },
            }
        },
    )
    return _normalize_response_payload(_parse_response_json(response))


def ocr_prescription(
    image: str | os.PathLike[str] | bytes | bytearray,
    *,
    client: Any | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> dict[str, str]:
    """Backward-friendly alias for ``extract_prescription_fields``."""

    return extract_prescription_fields(
        image,
        client=client,
        api_key=api_key,
        model=model,
    )


def image_to_data_url(image: str | os.PathLike[str] | bytes | bytearray) -> str:
    """Convert a supported image input to a validated data URL."""

    if isinstance(image, (bytes, bytearray)):
        return _bytes_to_data_url(bytes(image))

    image_text = os.fspath(image)
    if image_text.startswith("data:image/"):
        _validate_data_url(image_text)
        return image_text

    if image_text.startswith(("http://", "https://")):
        raise InvalidImageError("Image must be a local file path, bytes, or data URL.")

    path = Path(image_text).expanduser()
    if not path.exists():
        raise InvalidImageError(f"Image file does not exist: {path}")
    if not path.is_file():
        raise InvalidImageError(f"Image path is not a file: {path}")

    try:
        data = path.read_bytes()
    except OSError as exc:
        raise InvalidImageError(f"Could not read image file: {path}") from exc

    return _bytes_to_data_url(data)


def _build_openai_client(api_key: str | None) -> Any:
    resolved_key = api_key or os.getenv("OPENAI_API_KEY")
    if not resolved_key:
        raise MissingOpenAIAPIKeyError(
            "OPENAI_API_KEY is required to run prescription OCR."
        )

    from openai import OpenAI

    return OpenAI(api_key=resolved_key)


def _bytes_to_data_url(data: bytes) -> str:
    if not data:
        raise InvalidImageError("Image data is empty.")

    detected_mime = _detect_image_mime_type(data)

    encoded = base64.b64encode(data).decode("ascii")
    return f"data:{detected_mime};base64,{encoded}"


def _detect_image_mime_type(data: bytes) -> str:
    try:
        with Image.open(BytesIO(data)) as image:
            image.verify()
            image_format = image.format
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidImageError("Image data is not a valid image.") from exc

    if not image_format:
        raise InvalidImageError("Image format could not be determined.")
    return Image.MIME.get(image_format, f"image/{image_format.lower()}")


def _validate_data_url(data_url: str) -> None:
    header, separator, payload = data_url.partition(",")
    if not separator or not header.endswith(";base64"):
        raise InvalidImageError("Image data URL must be base64 encoded.")
    if not payload:
        raise InvalidImageError("Image data URL payload is empty.")
    try:
        decoded = base64.b64decode(payload, validate=True)
    except ValueError as exc:
        raise InvalidImageError("Image data URL contains invalid base64 data.") from exc
    _detect_image_mime_type(decoded)


def _parse_response_json(response: Any) -> dict[str, Any]:
    parsed = _find_parsed_response(response)
    if isinstance(parsed, dict):
        return parsed

    output_text = getattr(response, "output_text", None)
    if output_text:
        try:
            return json.loads(output_text)
        except json.JSONDecodeError as exc:
            raise OCRError("OpenAI OCR response was not valid JSON.") from exc

    response_dict = _response_to_dict(response)
    text_chunks = list(_walk_response_text(response_dict))
    if text_chunks:
        try:
            return json.loads("".join(text_chunks))
        except json.JSONDecodeError as exc:
            raise OCRError("OpenAI OCR response was not valid JSON.") from exc

    raise OCRError("OpenAI OCR response did not include structured output.")


def _find_parsed_response(value: Any) -> Any:
    if isinstance(value, dict):
        if "parsed" in value:
            return value["parsed"]
        for child in value.values():
            parsed = _find_parsed_response(child)
            if parsed is not None:
                return parsed
    elif isinstance(value, list):
        for child in value:
            parsed = _find_parsed_response(child)
            if parsed is not None:
                return parsed
    else:
        parsed = getattr(value, "parsed", None)
        if parsed is not None:
            return parsed
        output = getattr(value, "output", None)
        if output is not None:
            return _find_parsed_response(output)
        content = getattr(value, "content", None)
        if content is not None:
            return _find_parsed_response(content)
    return None


def _response_to_dict(response: Any) -> dict[str, Any]:
    if isinstance(response, dict):
        return response
    for method_name in ("model_dump", "dict"):
        method = getattr(response, method_name, None)
        if callable(method):
            return method()
    return {}


def _walk_response_text(value: Any) -> Any:
    if isinstance(value, dict):
        text = value.get("text")
        if isinstance(text, str):
            yield text
        for child in value.values():
            yield from _walk_response_text(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_response_text(child)


def _normalize_response_payload(payload: dict[str, Any]) -> dict[str, str]:
    product_names = payload.get("product_names", payload.get("product_name", ""))
    if isinstance(product_names, list):
        product_name = "\n".join(str(item).strip() for item in product_names if item)
    else:
        product_name = str(product_names or "").strip()

    normalized = {
        "patient_name": str(payload.get("patient_name") or "").strip(),
        "clinic_name": str(payload.get("clinic_name") or "").strip(),
        "product_name": product_name,
        "prescription_datetime": str(
            payload.get("prescription_datetime") or ""
        ).strip(),
    }
    return {field: normalized[field] for field in OCR_FIELDS}


ocr_image = extract_prescription_fields
run_ocr = extract_prescription_fields
extract_prescription = extract_prescription_fields
recognize_image = extract_prescription_fields
recognize_prescription = extract_prescription_fields
recognize_prescription_image = extract_prescription_fields

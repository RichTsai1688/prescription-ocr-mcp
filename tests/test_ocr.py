from __future__ import annotations

import base64
import json
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image

from prescription_ocr.ocr import (
    InvalidImageError,
    MissingOpenAIAPIKeyError,
    extract_prescription_fields,
    image_to_data_url,
    ocr_prescription,
)


class FakeResponses:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


class FakeClient:
    def __init__(self, response):
        self.responses = FakeResponses(response)


def png_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (2, 2), color="white").save(buffer, format="PNG")
    return buffer.getvalue()


def test_extract_prescription_fields_uses_responses_api_with_image_bytes():
    response_payload = {
        "patient_name": "王小明",
        "clinic_name": "健康診所",
        "product_names": ["藥品 A", "藥品 B"],
        "prescription_datetime": "2026/05/22 上午 10:30",
    }
    client = FakeClient(SimpleNamespace(output_text=json.dumps(response_payload)))

    result = extract_prescription_fields(
        png_bytes(),
        client=client,
        model="gpt-test",
    )

    assert result == {
        "patient_name": "王小明",
        "clinic_name": "健康診所",
        "product_name": "藥品 A\n藥品 B",
        "prescription_datetime": "2026/05/22 上午 10:30",
    }
    call = client.responses.calls[0]
    assert call["model"] == "gpt-test"
    assert call["text"]["format"]["type"] == "json_schema"
    assert call["input"][0]["content"][1]["type"] == "input_image"
    assert call["input"][0]["content"][1]["image_url"].startswith(
        "data:image/png;base64,"
    )


def test_ocr_prescription_alias_uses_same_extractor():
    response_payload = {
        "patient_name": "Alias",
        "clinic_name": "Clinic",
        "product_names": [],
        "prescription_datetime": "",
    }
    client = FakeClient(SimpleNamespace(output_text=json.dumps(response_payload)))

    result = ocr_prescription(png_bytes(), client=client)

    assert result["patient_name"] == "Alias"


def test_extract_prescription_fields_accepts_image_path_and_parsed_response(tmp_path):
    image_path = tmp_path / "prescription.png"
    image_path.write_bytes(png_bytes())
    client = FakeClient(
        {
            "output": [
                {
                    "content": [
                        {
                            "parsed": {
                                "patient_name": "Jane",
                                "clinic_name": "Clinic",
                                "product_names": ["One"],
                                "prescription_datetime": "May 22, 2026",
                            }
                        }
                    ]
                }
            ]
        }
    )

    result = extract_prescription_fields(image_path, client=client)

    assert result["patient_name"] == "Jane"
    assert result["clinic_name"] == "Clinic"
    assert result["product_name"] == "One"
    assert result["prescription_datetime"] == "May 22, 2026"


def test_image_to_data_url_accepts_valid_data_url():
    encoded = base64.b64encode(png_bytes()).decode("ascii")
    data_url = f"data:image/png;base64,{encoded}"

    assert image_to_data_url(data_url) == data_url


def test_extract_prescription_fields_requires_openai_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    with pytest.raises(MissingOpenAIAPIKeyError, match="OPENAI_API_KEY"):
        extract_prescription_fields(png_bytes())


def test_invalid_file_path_has_clear_error(tmp_path):
    missing_path = tmp_path / "missing.png"

    with pytest.raises(InvalidImageError, match="does not exist"):
        image_to_data_url(missing_path)


def test_invalid_bytes_have_clear_error():
    with pytest.raises(InvalidImageError, match="not a valid image"):
        image_to_data_url(b"not an image")

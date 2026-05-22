---
name: prescription-ocr-mcp
description: Use this skill when working on the local Prescription OCR project, especially to run its stdio MCP server, start the Web UI, manage prescription records, or recognize prescription images through the MCP tools.
---

# Prescription OCR MCP

## When To Use

Use this skill for `/Users/rich-new-mbp/Downloads/demo_處方簽` when the task involves the local prescription OCR MCP server, its Web UI, SQLite prescription records, or OCR extraction from prescription images.

## Workflow

1. Work from the project root:
   ```bash
   cd /Users/rich-new-mbp/Downloads/demo_處方簽
   ```
2. Install or refresh dependencies if needed:
   ```bash
   /opt/homebrew/bin/python3.12 -m venv .venv
   . .venv/bin/activate
   python -m pip install -e ".[dev]"
   ```
3. Run the stdio MCP server:
   ```bash
   . .venv/bin/activate
   python -m prescription_ocr.mcp_server
   ```
4. In MCP clients, use the exposed tools:
   `start_web_ui`, `list_prescriptions`, `create_prescription`, `update_prescription`, `delete_prescription`, and `recognize_prescription_image`.

## Default Image-To-Database Flow

When the user asks to process a prescription image with this skill, follow this exact flow by default:

1. Use the current project's OpenAI key from `.env` or `src/prescription_ocr/.env`.
2. Run OCR on the provided image path with `prescription_ocr.ocr.extract_prescription_fields`.
3. If OCR succeeds, immediately insert the recognized fields into the local SQLite database through `prescription_ocr.db.create_prescription`.
4. The target database is the current project default: `data/prescriptions.sqlite3`.
5. Report both the recognized fields and the saved record id.

Use this command shape for direct ingestion:

```bash
cd /Users/rich-new-mbp/Downloads/demo_處方簽
. .venv/bin/activate
IMAGE_PATH="tests/test image2.png" python - <<'PY'
import json
import os

import prescription_ocr.config
from prescription_ocr.db import create_prescription, list_prescriptions
from prescription_ocr.ocr import extract_prescription_fields

image_path = os.environ["IMAGE_PATH"]
recognized = extract_prescription_fields(image_path)
saved = create_prescription(recognized)

print("recognized=")
print(json.dumps(recognized, ensure_ascii=False, indent=2))
print("saved=")
print(json.dumps(saved, ensure_ascii=False, indent=2))
print("record_count=", len(list_prescriptions()))
PY
```

For MCP clients, the equivalent shortcut is `recognize_prescription_image(image_path, save=True)`.

## Test And Verify

Run focused checks before handing off:

```bash
. .venv/bin/activate
python -m compileall src/prescription_ocr
pytest
```

Use Python 3.12 or newer; the system `/usr/bin/python3` is Python 3.9 on this machine and cannot install the current `mcp` package. If `mcp` is missing, install the project dependencies and retry.

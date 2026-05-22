# Prescription OCR MCP

Prescription OCR MCP is a local prescription recognition tool with three parts:

- a stdio MCP server for agent/tool integration
- a FastAPI Web UI for camera capture, image upload, review, and CRUD
- a local SQLite database for prescription records

OCR uses the OpenAI Responses API with image input and structured JSON output. The app extracts these fields:

- `patient_name`
- `clinic_name`
- `product_name`
- `prescription_datetime`

If an image contains multiple product names, they are stored as newline-separated text in `product_name`.

## Features

- Capture an image from the browser camera on localhost.
- Upload an image file and run OCR.
- Review and edit OCR results before saving.
- Add, edit, delete, and list prescription records.
- Store data locally in SQLite.
- Expose the same workflow through stdio MCP tools.
- Includes a Codex skill definition under `skills/prescription-ocr-mcp`.

## Requirements

- macOS or Linux
- Python 3.12 or newer
- An OpenAI API key with access to a vision-capable model

On this machine, `/usr/bin/python3` is Python 3.9, which is too old for the current `mcp` package. Use Homebrew Python 3.12 or another Python 3.12+ interpreter.

## Setup

From the project root:

```bash
cd /Users/rich-new-mbp/Downloads/demo_處方簽
/opt/homebrew/bin/python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
```

Create an environment file. The preferred location is the project root:

```bash
cat > .env <<'EOF'
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=gpt-5-mini
EOF
```

The app also supports `src/prescription_ocr/.env` for local development. For compatibility with an existing local file, these API key aliases are accepted:

- `OPENAI_API_KEY`
- `openai_apikey`
- `OPENAI_APIKEY`
- `OPENAI_KEY`

Do not commit `.env`; it is ignored by git.

## Run The Web UI

```bash
. .venv/bin/activate
python -m prescription_ocr.web
```

Open:

```text
http://127.0.0.1:8787
```

The Web UI supports:

- opening the camera
- taking a photo for OCR
- uploading an image for OCR
- editing extracted fields
- saving records
- editing and deleting existing records

The SQLite database is created automatically at:

```text
data/prescriptions.sqlite3
```

The database is local runtime data and is ignored by git.

## Run The MCP Server

```bash
. .venv/bin/activate
python -m prescription_ocr.mcp_server
```

The stdio MCP server exposes these tools:

- `start_web_ui(host="127.0.0.1", port=8787)`
- `list_prescriptions()`
- `create_prescription(patient_name, clinic_name, product_name, prescription_datetime)`
- `update_prescription(id, patient_name=None, clinic_name=None, product_name=None, prescription_datetime=None)`
- `delete_prescription(id)`
- `recognize_prescription_image(image_path, save=False)`

`recognize_prescription_image(..., save=True)` runs OCR and saves the recognized fields to SQLite.

## Codex Skill

The project includes a skill definition:

```text
skills/prescription-ocr-mcp/SKILL.md
```

To install it into this user's Codex skills directory:

```bash
rm -rf /Users/rich-new-mbp/.codex/skills/prescription-ocr-mcp
cp -R skills/prescription-ocr-mcp /Users/rich-new-mbp/.codex/skills/prescription-ocr-mcp
```

After installation, use `prescription-ocr-mcp` when asking Codex to run or maintain this local app.

## Tests

Run the full test suite:

```bash
. .venv/bin/activate
PYTHONDONTWRITEBYTECODE=1 python -m pytest -q
```

Current test coverage includes:

- SQLite initialization and CRUD
- OCR image handling with mocked OpenAI client
- FastAPI Web UI/API endpoints
- missing/not-found behavior

For a real OCR smoke test with a local image:

```bash
. .venv/bin/activate
python - <<'PY'
import json
import prescription_ocr.config
from prescription_ocr.ocr import extract_prescription_fields

result = extract_prescription_fields("tests/test_img.png")
print(json.dumps(result, ensure_ascii=False, indent=2))
PY
```

`tests/test_img.png` is ignored by git because it is a local manual test image.

## Project Layout

```text
src/prescription_ocr/
  config.py       environment and path configuration
  db.py           SQLite initialization and CRUD
  schema.py       shared field names and SQL schema
  ocr.py          OpenAI Vision OCR extraction
  web.py          FastAPI application
  mcp_server.py   stdio MCP tools
  static/         browser UI files

tests/
  test_db.py
  test_ocr.py
  test_web.py

skills/
  prescription-ocr-mcp/
```

## Notes

- OCR requires network access and a valid OpenAI API key.
- If a model returns an access error, set `OPENAI_MODEL` to a vision-capable model available to your OpenAI project.
- The default model is `gpt-5-mini` because it is available in the current tested project.
- Secrets, virtual environments, caches, local SQLite files, and manual test images are excluded by `.gitignore`.

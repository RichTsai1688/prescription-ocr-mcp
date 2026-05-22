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

## Test And Verify

Run focused checks before handing off:

```bash
. .venv/bin/activate
python -m compileall src/prescription_ocr
pytest
```

Use Python 3.12 or newer; the system `/usr/bin/python3` is Python 3.9 on this machine and cannot install the current `mcp` package. If `mcp` is missing, install the project dependencies and retry.

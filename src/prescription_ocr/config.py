from __future__ import annotations

import os
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parents[1]

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - dependency is declared for normal installs
    load_dotenv = None

if load_dotenv is not None:
    load_dotenv(PROJECT_ROOT / ".env")
    load_dotenv(PACKAGE_ROOT / ".env")

for alias in ("openai_apikey", "OPENAI_APIKEY", "OPENAI_KEY"):
    if not os.getenv("OPENAI_API_KEY") and os.getenv(alias):
        os.environ["OPENAI_API_KEY"] = os.getenv(alias, "")

DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "prescriptions.sqlite3"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8787
DEFAULT_OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5-mini")


def get_db_path(path: str | os.PathLike[str] | None = None) -> Path:
    if path:
        return Path(path).expanduser().resolve()
    env_path = os.getenv("PRESCRIPTION_OCR_DB")
    if env_path:
        return Path(env_path).expanduser().resolve()
    return DEFAULT_DB_PATH

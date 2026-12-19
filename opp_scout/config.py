from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_env_file(env_path: Path | None = None) -> None:
    target = env_path or (PROJECT_ROOT / ".env")
    if not target.exists():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(target, override=False)
        return
    except ImportError:
        pass

    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def get_db_path(override: str | Path | None = None) -> Path:
    load_env_file()
    raw = str(override) if override is not None else os.environ.get("OPP_SCOUT_DB_PATH", "data/opportunities.db")
    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_feeds_path() -> Path:
    load_env_file()
    raw = os.environ.get("OPP_FEEDS_FILE", "feeds.json")
    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def get_flask_config() -> tuple[str, int, bool]:
    load_env_file()
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5003"))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() in {"1", "true", "yes"}
    return host, port, debug

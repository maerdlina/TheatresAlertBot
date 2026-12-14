
import json
from pathlib import Path

DB_PATH = Path("storage/events.json")
OFFSET_PATH = Path("storage/telegram_offset.json")


def load_state() -> dict:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    if not DB_PATH.exists():
        return {
            "initialized": False,
            "theatres": {},
            "theatre_status": {},
        }

    try:
        return json.loads(DB_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {
            "initialized": False,
            "theatres": {},
            "theatre_status": {},
        }


def save_state(state: dict) -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    temp = DB_PATH.with_suffix(".tmp")
    temp.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temp.replace(DB_PATH)


def load_update_offset() -> int | None:
    OFFSET_PATH.parent.mkdir(parents=True, exist_ok=True)

    if not OFFSET_PATH.exists():
        return None

    try:
        data = json.loads(OFFSET_PATH.read_text(encoding="utf-8"))
        return data.get("offset")
    except (json.JSONDecodeError, OSError, TypeError):
        return None


def save_update_offset(offset: int) -> None:
    OFFSET_PATH.parent.mkdir(parents=True, exist_ok=True)

    temp = OFFSET_PATH.with_suffix(".tmp")
    temp.write_text(
        json.dumps({"offset": offset}, indent=2),
        encoding="utf-8",
    )
    temp.replace(OFFSET_PATH)

# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\config.py
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR: Path = Path(__file__).resolve().parent
DB_PATH: Path = BASE_DIR / (os.environ.get("DB_PATH") or "bot_database.sqlite3")
FILES_DIR: Path = BASE_DIR / (os.environ.get("FILES_DIR") or "files")
LOGS_DIR: Path = BASE_DIR / (os.environ.get("LOGS_DIR") or "logs")

INITIAL_BALANCE: int = int(os.environ.get("INITIAL_BALANCE") or "3")
REFERRAL_BONUS: int = int(os.environ.get("REFERRAL_BONUS") or "2")
DAILY_FREE_CREDIT: int = int(os.environ.get("DAILY_FREE_CREDIT") or "1")
DAILY_FREE_COOLDOWN_SECONDS: int = 24 * 60 * 60
DAILY_LIMIT: int = int(os.environ.get("DAILY_LIMIT") or "20")

PRICES: dict[str, int] = {
    "slide": 1,
    "document": 2,
    "pro_slide": 2,
    "3d_slide": 2,
    "animated_outro": 1,
    "quiz": 1,
    "crossword": 1,
    "image": 2,
    "infographic": 2,
}

ADMIN_CONTACT: str = (os.environ.get("ADMIN_CONTACT") or "@admin").strip()


def _parse_admin_ids(raw_value: str | None) -> list[int]:
    """Muhit o'zgaruvchisidan vergul bilan ajratilgan admin Telegram ID ro'yxatini oladi."""
    if not raw_value:
        return []
    result: list[int] = []
    for part in raw_value.split(","):
        cleaned = part.strip()
        if cleaned.isdigit():
            uid = int(cleaned)
            if uid not in result:
                result.append(uid)
    return result


ADMIN_IDS: list[int] = _parse_admin_ids(os.environ.get("ADMIN_IDS"))


def is_admin(user_id: int | None) -> bool:
    """Berilgan Telegram ID adminlar ro'yxatida bor-yo'qligini tekshiradi."""
    if user_id is None:
        return False
    return int(user_id) in ADMIN_IDS

import os as _os
try:
    from dotenv import load_dotenv as _load_dotenv
    _load_dotenv()
except Exception:
    pass

BOT_TOKEN: str = next(
    (_os.getenv(_k, "").strip() for _k in ("BOT_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_TOKEN", "TOKEN") if _os.getenv(_k)),
    "",
)

import os as _os
try:
    from dotenv import load_dotenv as _load_dotenv
    _load_dotenv()
except Exception:
    pass

BOT_TOKEN: str = next(
    (_os.getenv(_k, "").strip() for _k in ("BOT_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_TOKEN", "TOKEN") if _os.getenv(_k)),
    "",
)
# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\database.py
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import aiosqlite

from config import (
    DAILY_FREE_COOLDOWN_SECONDS,
    DAILY_FREE_CREDIT,
    DAILY_LIMIT,
    DB_PATH,
    INITIAL_BALANCE,
    PRICES,
    REFERRAL_BONUS,
    is_admin,
)


class InsufficientBalanceError(Exception):
    """Foydalanuvchi balansida yetarli kredit bo'lmaganda ko'tariladi."""


class DailyLimitExceededError(Exception):
    """Foydalanuvchi kunlik generatsiya limitidan oshganda ko'tariladi."""


def _utc_now_iso() -> str:
    """Joriy UTC vaqtni ISO formatda qaytaradi."""
    return datetime.now(timezone.utc).isoformat()


def _utc_now_ts() -> int:
    """Joriy UTC vaqtni butun sonli Unix timestamp ko'rinishida qaytaradi."""
    return int(time.time())


def _utc_today_str() -> str:
    """Joriy UTC sanani YYYY-MM-DD formatda qaytaradi."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _normalize_topic_key(mavzu: str) -> str:
    """Mavzu matnini keshda solishtirish uchun normallashtiradi."""
    return " ".join((mavzu or "").strip().lower().split())


def _normalize_level(daraja: str) -> str:
    """Daraja qiymatini standart ko'rinishga keltiradi."""
    cleaned = (daraja or "bakalavr").strip().lower()
    if cleaned in {"maktab", "bakalavr", "magistr"}:
        return cleaned
    return "bakalavr"


async def _get_table_columns(db: aiosqlite.Connection, table_name: str) -> set[str]:
    """Jadvaldagi mavjud ustun nomlarini PRAGMA table_info orqali oladi."""
    cursor = await db.execute(f"PRAGMA table_info({table_name});")
    rows = await cursor.fetchall()
    return {str(row[1]) for row in rows}


async def run_migrations(db: aiosqlite.Connection) -> None:
    """Mavjud jadvallarni o'chirmasdan yangi ustunlarni xavfsiz qo'shadi."""
    user_columns = await _get_table_columns(db, "users")
    migrations: list[tuple[str, str]] = [
        ("last_free_at", "ALTER TABLE users ADD COLUMN last_free_at INTEGER;"),
        ("referred_by", "ALTER TABLE users ADD COLUMN referred_by INTEGER;"),
        ("referral_count", "ALTER TABLE users ADD COLUMN referral_count INTEGER NOT NULL DEFAULT 0;"),
        ("referral_earned", "ALTER TABLE users ADD COLUMN referral_earned INTEGER NOT NULL DEFAULT 0;"),
        ("is_banned", "ALTER TABLE users ADD COLUMN is_banned INTEGER NOT NULL DEFAULT 0;"),
        ("is_blocked", "ALTER TABLE users ADD COLUMN is_blocked INTEGER NOT NULL DEFAULT 0;"),
        ("created_at", "ALTER TABLE users ADD COLUMN created_at TEXT;"),
    ]
    for column_name, alter_sql in migrations:
        if column_name not in user_columns:
            await db.execute(alter_sql)

    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS daily_usage (
            user_id INTEGER NOT NULL,
            day_utc TEXT NOT NULL,
            count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (user_id, day_utc)
        );
        """
    )

    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            mavzu TEXT NOT NULL,
            daraja TEXT NOT NULL,
            tahlil_json TEXT NOT NULL,
            konsepsiya_json TEXT,
            created_at TEXT NOT NULL
        );
        """
    )

    analysis_columns = await _get_table_columns(db, "analyses")
    analysis_migrations: list[tuple[str, str]] = [
        ("user_id", "ALTER TABLE analyses ADD COLUMN user_id INTEGER;"),
        ("mavzu", "ALTER TABLE analyses ADD COLUMN mavzu TEXT NOT NULL DEFAULT '';"),
        ("daraja", "ALTER TABLE analyses ADD COLUMN daraja TEXT NOT NULL DEFAULT 'bakalavr';"),
        ("tahlil_json", "ALTER TABLE analyses ADD COLUMN tahlil_json TEXT NOT NULL DEFAULT '{}';"),
        ("konsepsiya_json", "ALTER TABLE analyses ADD COLUMN konsepsiya_json TEXT;"),
        ("created_at", "ALTER TABLE analyses ADD COLUMN created_at TEXT NOT NULL DEFAULT '';"),
    ]
    for column_name, alter_sql in analysis_migrations:
        if column_name not in analysis_columns:
            await db.execute(alter_sql)


async def init_db(db_path: str | Path | None = None) -> Path:
    """Bazani ishga tushiradi, jadvallarni yaratadi va migratsiyalarni bajaradi."""
    target = Path(db_path) if db_path else DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)

    async with aiosqlite.connect(target) as db:
        await db.execute("PRAGMA journal_mode=WAL;")
        await db.execute("PRAGMA foreign_keys=ON;")

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                balance INTEGER NOT NULL DEFAULT 3,
                last_free_at INTEGER,
                referred_by INTEGER,
                referral_count INTEGER NOT NULL DEFAULT 0,
                referral_earned INTEGER NOT NULL DEFAULT 0,
                is_banned INTEGER NOT NULL DEFAULT 0,
                is_blocked INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            """
        )

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                file_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
            );
            """
        )

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount INTEGER NOT NULL,
                tx_type TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
            );
            """
        )

        await run_migrations(db)

        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_files_user_id_id ON files (user_id, id DESC);"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_transactions_user_id_id ON transactions (user_id, id DESC);"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_users_referred_by ON users (referred_by);"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_analyses_lookup ON analyses (user_id, daraja, created_at DESC);"
        )

        await db.commit()

    return target


async def save_analysis(
    mavzu: str,
    daraja: str,
    tahlil_json: dict[str, Any] | str,
    konsepsiya_json: dict[str, Any] | str | None = None,
    user_id: int | None = None,
    db_path: str | Path | None = None,
) -> int:
    """Tahlil va konsepsiya JSON ma'lumotlarini analyses jadvaliga saqlaydi."""
    target = Path(db_path) if db_path else DB_PATH
    await init_db(target)

    clean_topic = " ".join((mavzu or "").strip().split())
    clean_level = _normalize_level(daraja)
    tahlil_str = (
        tahlil_json
        if isinstance(tahlil_json, str)
        else json.dumps(tahlil_json, ensure_ascii=False)
    )
    konsepsiya_str: str | None = None
    if konsepsiya_json is not None:
        konsepsiya_str = (
            konsepsiya_json
            if isinstance(konsepsiya_json, str)
            else json.dumps(konsepsiya_json, ensure_ascii=False)
        )

    now_iso = _utc_now_iso()

    async with aiosqlite.connect(target) as db:
        await db.execute("BEGIN IMMEDIATE;")
        try:
            cursor = await db.execute(
                """
                INSERT INTO analyses (user_id, mavzu, daraja, tahlil_json, konsepsiya_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (user_id, clean_topic, clean_level, tahlil_str, konsepsiya_str, now_iso),
            )
            row_id = int(cursor.lastrowid)
            await db.commit()
            return row_id
        except Exception:
            await db.rollback()
            raise


async def get_recent_analysis(
    mavzu: str,
    daraja: str,
    user_id: int | None = None,
    max_age_hours: int = 24,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """
    Berilgan foydalanuvchi + mavzu + daraja uchun oxirgi max_age_hours ichidagi tahlilni qaytaradi.
    Topilsa {"id": ..., "tahlil": dict, "konsepsiya": dict | None, "created_at": ...} qaytaradi.
    """
    target = Path(db_path) if db_path else DB_PATH
    if not target.exists():
        return None
    await init_db(target)

    topic_key = _normalize_topic_key(mavzu)
    clean_level = _normalize_level(daraja)
    cutoff_iso = (datetime.now(timezone.utc) - timedelta(hours=max(1, int(max_age_hours)))).isoformat()

    async with aiosqlite.connect(target) as db:
        db.row_factory = aiosqlite.Row
        if user_id is not None:
            cursor = await db.execute(
                """
                SELECT id, user_id, mavzu, daraja, tahlil_json, konsepsiya_json, created_at
                FROM analyses
                WHERE user_id = ? AND daraja = ? AND created_at >= ?
                ORDER BY id DESC
                LIMIT 30;
                """,
                (int(user_id), clean_level, cutoff_iso),
            )
        else:
            cursor = await db.execute(
                """
                SELECT id, user_id, mavzu, daraja, tahlil_json, konsepsiya_json, created_at
                FROM analyses
                WHERE user_id IS NULL AND daraja = ? AND created_at >= ?
                ORDER BY id DESC
                LIMIT 30;
                """,
                (clean_level, cutoff_iso),
            )

        rows = await cursor.fetchall()
        for row in rows:
            if _normalize_topic_key(str(row["mavzu"] or "")) == topic_key:
                try:
                    tahlil_data = json.loads(row["tahlil_json"])
                except Exception:
                    continue
                if not isinstance(tahlil_data, dict):
                    continue

                konsepsiya_data: dict[str, Any] | None = None
                if row["konsepsiya_json"]:
                    try:
                        parsed_k = json.loads(row["konsepsiya_json"])
                        if isinstance(parsed_k, dict):
                            konsepsiya_data = parsed_k
                    except Exception:
                        konsepsiya_data = None

                return {
                    "id": int(row["id"]),
                    "user_id": row["user_id"],
                    "mavzu": str(row["mavzu"]),
                    "daraja": str(row["daraja"]),
                    "tahlil": tahlil_data,
                    "konsepsiya": konsepsiya_data,
                    "created_at": str(row["created_at"]),
                }

    return None


async def get_analysis_by_id(
    analysis_id: int,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """ID bo'yicha saqlangan tahlil va konsepsiyani qaytaradi."""
    target = Path(db_path) if db_path else DB_PATH
    if not target.exists():
        return None
    await init_db(target)

    async with aiosqlite.connect(target) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT id, user_id, mavzu, daraja, tahlil_json, konsepsiya_json, created_at
            FROM analyses
            WHERE id = ?;
            """,
            (int(analysis_id),),
        )
        row = await cursor.fetchone()
        if not row:
            return None

        tahlil_data = json.loads(row["tahlil_json"])
        konsepsiya_data = json.loads(row["konsepsiya_json"]) if row["konsepsiya_json"] else None
        return {
            "id": int(row["id"]),
            "user_id": row["user_id"],
            "mavzu": str(row["mavzu"]),
            "daraja": str(row["daraja"]),
            "tahlil": tahlil_data if isinstance(tahlil_data, dict) else {},
            "konsepsiya": konsepsiya_data if isinstance(konsepsiya_data, dict) else None,
            "created_at": str(row["created_at"]),
        }


async def get_or_create_user(
    user_id: int,
    username: str | None = None,
    referrer_id: int | None = None,
    initial_balance: int | None = None,
    db_path: str | Path | None = None,
) -> tuple[dict[str, Any], bool, int | None]:
    """Foydalanuvchini oladi yoki yaratadi va referal bonusni bir marta beradi."""
    target = Path(db_path) if db_path else DB_PATH
    start_balance = INITIAL_BALANCE if initial_balance is None else int(initial_balance)
    now_iso = _utc_now_iso()
    clean_username = username.lstrip("@").strip() if username else None
    is_new = False
    awarded_referrer_id: int | None = None

    async with aiosqlite.connect(target) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys=ON;")
        await db.execute("BEGIN IMMEDIATE;")

        try:
            cursor = await db.execute(
                """
                SELECT user_id, username, balance, last_free_at, referred_by,
                       referral_count, referral_earned, is_banned, is_blocked, created_at
                FROM users
                WHERE user_id = ?;
                """,
                (user_id,),
            )
            row = await cursor.fetchone()

            if row is None:
                is_new = True
                valid_referrer_id: int | None = None

                if (
                    referrer_id is not None
                    and int(referrer_id) > 0
                    and int(referrer_id) != int(user_id)
                ):
                    ref_cur = await db.execute(
                        "SELECT user_id FROM users WHERE user_id = ?;",
                        (int(referrer_id),),
                    )
                    ref_row = await ref_cur.fetchone()
                    if ref_row is not None:
                        valid_referrer_id = int(referrer_id)

                await db.execute(
                    """
                    INSERT INTO users (
                        user_id, username, balance, last_free_at, referred_by,
                        referral_count, referral_earned, is_banned, is_blocked, created_at
                    )
                    VALUES (?, ?, ?, NULL, ?, 0, 0, 0, 0, ?);
                    """,
                    (user_id, clean_username, start_balance, valid_referrer_id, now_iso),
                )

                if start_balance != 0:
                    await db.execute(
                        """
                        INSERT INTO transactions (user_id, amount, tx_type, note, created_at)
                        VALUES (?, ?, ?, ?, ?);
                        """,
                        (user_id, start_balance, "welcome_bonus", "Boshlang'ich bepul balans", now_iso),
                    )

                if valid_referrer_id is not None and REFERRAL_BONUS > 0:
                    await db.execute(
                        """
                        UPDATE users
                        SET balance = balance + ?,
                            referral_count = referral_count + 1,
                            referral_earned = referral_earned + ?
                        WHERE user_id = ?;
                        """,
                        (REFERRAL_BONUS, REFERRAL_BONUS, valid_referrer_id),
                    )
                    await db.execute(
                        """
                        INSERT INTO transactions (user_id, amount, tx_type, note, created_at)
                        VALUES (?, ?, ?, ?, ?);
                        """,
                        (
                            valid_referrer_id,
                            REFERRAL_BONUS,
                            "referral_bonus",
                            f"Taklif qilingan foydalanuvchi ID: {user_id}",
                            now_iso,
                        ),
                    )
                    awarded_referrer_id = valid_referrer_id
            else:
                updates: list[str] = []
                params: list[Any] = []
                if clean_username and clean_username != row["username"]:
                    updates.append("username = ?")
                    params.append(clean_username)
                if not row["created_at"]:
                    updates.append("created_at = ?")
                    params.append(now_iso)
                if updates:
                    params.append(user_id)
                    await db.execute(
                        f"UPDATE users SET {', '.join(updates)} WHERE user_id = ?;",
                        params,
                    )

            cur_after = await db.execute(
                """
                SELECT user_id, username, balance, last_free_at, referred_by,
                       referral_count, referral_earned, is_banned, is_blocked, created_at
                FROM users
                WHERE user_id = ?;
                """,
                (user_id,),
            )
            updated = await cur_after.fetchone()
            await db.commit()

            user_dict = {
                "user_id": int(updated["user_id"]),
                "username": updated["username"],
                "balance": int(updated["balance"]),
                "last_free_at": updated["last_free_at"],
                "referred_by": updated["referred_by"],
                "referral_count": int(updated["referral_count"] or 0),
                "referral_earned": int(updated["referral_earned"] or 0),
                "is_banned": int(updated["is_banned"] or 0),
                "is_blocked": int(updated["is_blocked"] or 0),
                "created_at": updated["created_at"],
            }
            return user_dict, is_new, awarded_referrer_id
        except Exception:
            await db.rollback()
            raise


async def get_balance(
    user_id: int,
    db_path: str | Path | None = None,
) -> int:
    """Foydalanuvchining joriy kredit balansini qaytaradi."""
    if is_admin(user_id):
        return 999999

    target = Path(db_path) if db_path else DB_PATH
    async with aiosqlite.connect(target) as db:
        cursor = await db.execute(
            "SELECT balance FROM users WHERE user_id = ?;",
            (user_id,),
        )
        row = await cursor.fetchone()
        return int(row[0]) if row else 0


async def change_balance(
    user_id: int,
    delta: int,
    tx_type: str = "adjustment",
    note: str = "",
    username: str | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Balansni atomik o'zgartiradi va tranzaksiyani yozadi."""
    if not isinstance(delta, int) or isinstance(delta, bool):
        raise ValueError("delta butun son (int) bo'lishi kerak.")

    target = Path(db_path) if db_path else DB_PATH
    now_iso = _utc_now_iso()
    clean_username = username.lstrip("@").strip() if username else None

    async with aiosqlite.connect(target) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys=ON;")
        await db.execute("BEGIN IMMEDIATE;")

        try:
            cur = await db.execute(
                "SELECT user_id, balance FROM users WHERE user_id = ?;",
                (user_id,),
            )
            row = await cur.fetchone()

            if row is None:
                if delta < 0:
                    await db.rollback()
                    raise InsufficientBalanceError("Foydalanuvchi topilmadi yoki balans yetarli emas.")
                await db.execute(
                    """
                    INSERT INTO users (
                        user_id, username, balance, last_free_at, referred_by,
                        referral_count, referral_earned, is_banned, is_blocked, created_at
                    )
                    VALUES (?, ?, ?, NULL, NULL, 0, 0, 0, 0, ?);
                    """,
                    (user_id, clean_username, INITIAL_BALANCE, now_iso),
                )
                if INITIAL_BALANCE != 0:
                    await db.execute(
                        """
                        INSERT INTO transactions (user_id, amount, tx_type, note, created_at)
                        VALUES (?, ?, ?, ?, ?);
                        """,
                        (user_id, INITIAL_BALANCE, "welcome_bonus", "Boshlang'ich bepul balans", now_iso),
                    )

            if delta < 0:
                needed = abs(delta)
                upd = await db.execute(
                    """
                    UPDATE users
                    SET balance = balance - ?
                    WHERE user_id = ? AND balance >= ?;
                    """,
                    (needed, user_id, needed),
                )
                if upd.rowcount == 0:
                    await db.rollback()
                    raise InsufficientBalanceError("Balansda mablag' yetarli emas.")
            elif delta > 0:
                await db.execute(
                    """
                    UPDATE users
                    SET balance = balance + ?
                    WHERE user_id = ?;
                    """,
                    (delta, user_id),
                )

            if delta != 0:
                await db.execute(
                    """
                    INSERT INTO transactions (user_id, amount, tx_type, note, created_at)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    (user_id, delta, tx_type, note[:300], now_iso),
                )

            bal_cur = await db.execute(
                "SELECT balance FROM users WHERE user_id = ?;",
                (user_id,),
            )
            bal_row = await bal_cur.fetchone()
            new_balance = int(bal_row["balance"]) if bal_row else 0

            await db.commit()
            return {
                "user_id": user_id,
                "balance": new_balance,
                "delta": delta,
                "tx_type": tx_type,
                "note": note,
            }
        except Exception:
            await db.rollback()
            raise


async def check_can_generate(
    user_id: int,
    kind: str,
    db_path: str | Path | None = None,
) -> tuple[bool, str]:
    """Generatsiyadan oldin kunlik limit va kredit yetarliligini tekshiradi."""
    if is_admin(user_id):
        return True, ""

    cost = int(PRICES.get(kind, 1))
    today_str = _utc_today_str()
    target = Path(db_path) if db_path else DB_PATH

    async with aiosqlite.connect(target) as db:
        db.row_factory = aiosqlite.Row
        cur_u = await db.execute(
            "SELECT balance, is_banned FROM users WHERE user_id = ?;",
            (user_id,),
        )
        u_row = await cur_u.fetchone()
        if u_row is None:
            return False, "Foydalanuvchi bazada topilmadi. /start bosing."
        if int(u_row["is_banned"] or 0) == 1:
            return False, "Siz botdan foydalanishdan bloklangansiz."

        cur_d = await db.execute(
            "SELECT count FROM daily_usage WHERE user_id = ? AND day_utc = ?;",
            (user_id, today_str),
        )
        d_row = await cur_d.fetchone()
        used_today = int(d_row["count"]) if d_row else 0
        if used_today >= DAILY_LIMIT:
            return False, f"Kunlik generatsiya limiti ({DAILY_LIMIT} ta) tugadi. Ertaga (UTC) urinib ko'ring."

        balance = int(u_row["balance"] or 0)
        if balance < cost:
            return False, f"Kredit yetarli emas. Kerak: {cost}, sizda: {balance}."

    return True, ""


async def charge_credit_for_generation(
    user_id: int,
    kind: str,
    note: str = "",
    username: str | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Generatsiya muvaffaqiyatli tugagandan keyin kredit yechadi va kunlik limitni oshiradi."""
    today_str = _utc_today_str()
    target = Path(db_path) if db_path else DB_PATH
    now_iso = _utc_now_iso()

    if is_admin(user_id):
        async with aiosqlite.connect(target) as db:
            await db.execute("BEGIN IMMEDIATE;")
            try:
                await db.execute(
                    """
                    INSERT INTO daily_usage (user_id, day_utc, count)
                    VALUES (?, ?, 1)
                    ON CONFLICT(user_id, day_utc) DO UPDATE SET count = count + 1;
                    """,
                    (user_id, today_str),
                )
                await db.commit()
            except Exception:
                await db.rollback()
                raise
        return {"user_id": user_id, "charged": 0, "balance": 999999}

    cost = int(PRICES.get(kind, 1))
    clean_username = username.lstrip("@").strip() if username else None

    async with aiosqlite.connect(target) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("BEGIN IMMEDIATE;")
        try:
            cur_u = await db.execute(
                "SELECT user_id FROM users WHERE user_id = ?;",
                (user_id,),
            )
            if await cur_u.fetchone() is None:
                await db.execute(
                    """
                    INSERT INTO users (
                        user_id, username, balance, last_free_at, referred_by,
                        referral_count, referral_earned, is_banned, is_blocked, created_at
                    )
                    VALUES (?, ?, ?, NULL, NULL, 0, 0, 0, 0, ?);
                    """,
                    (user_id, clean_username, INITIAL_BALANCE, now_iso),
                )

            upd = await db.execute(
                """
                UPDATE users
                SET balance = balance - ?
                WHERE user_id = ? AND balance >= ?;
                """,
                (cost, user_id, cost),
            )
            if upd.rowcount == 0:
                await db.rollback()
                raise InsufficientBalanceError("Generatsiya yakunida kredit yetarli emas.")

            await db.execute(
                """
                INSERT INTO daily_usage (user_id, day_utc, count)
                VALUES (?, ?, 1)
                ON CONFLICT(user_id, day_utc) DO UPDATE SET count = count + 1;
                """,
                (user_id, today_str),
            )

            await db.execute(
                """
                INSERT INTO transactions (user_id, amount, tx_type, note, created_at)
                VALUES (?, ?, ?, ?, ?);
                """,
                (user_id, -cost, f"gen_{kind}", note[:300] or f"{kind} generatsiyasi", now_iso),
            )

            bal_cur = await db.execute(
                "SELECT balance FROM users WHERE user_id = ?;",
                (user_id,),
            )
            bal_row = await bal_cur.fetchone()
            new_balance = int(bal_row["balance"]) if bal_row else 0

            await db.commit()
            return {"user_id": user_id, "charged": cost, "balance": new_balance}
        except Exception:
            await db.rollback()
            raise


async def refund_credit_for_generation(
    user_id: int,
    kind: str,
    note: str = "",
    username: str | None = None,
    db_path: str | Path | None = None,
) -> None:
    """Xato holatida yechilgan kreditni qaytaradi."""
    if is_admin(user_id):
        return
    cost = int(PRICES.get(kind, 1))
    if cost > 0:
        await change_balance(
            user_id=user_id,
            delta=cost,
            tx_type=f"refund_{kind}",
            note=note[:300] or f"Xato sabab kredit qaytarildi ({kind})",
            username=username,
            db_path=db_path,
        )


async def claim_daily_free_credit(
    user_id: int,
    username: str | None = None,
    db_path: str | Path | None = None,
) -> tuple[bool, int, int]:
    """24 soatda 1 marta DAILY_FREE_CREDIT beradi (UTC timestamp)."""
    target = Path(db_path) if db_path else DB_PATH
    now_ts = _utc_now_ts()
    now_iso = _utc_now_iso()
    clean_username = username.lstrip("@").strip() if username else None

    async with aiosqlite.connect(target) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("BEGIN IMMEDIATE;")
        try:
            cur = await db.execute(
                "SELECT user_id, balance, last_free_at FROM users WHERE user_id = ?;",
                (user_id,),
            )
            row = await cur.fetchone()

            if row is None:
                await db.execute(
                    """
                    INSERT INTO users (
                        user_id, username, balance, last_free_at, referred_by,
                        referral_count, referral_earned, is_banned, is_blocked, created_at
                    )
                    VALUES (?, ?, ?, NULL, NULL, 0, 0, 0, 0, ?);
                    """,
                    (user_id, clean_username, INITIAL_BALANCE, now_iso),
                )
                last_free_at = None
                current_bal = INITIAL_BALANCE
            else:
                last_free_at = row["last_free_at"]
                current_bal = int(row["balance"] or 0)

            if last_free_at is not None:
                elapsed = now_ts - int(last_free_at)
                if elapsed < DAILY_FREE_COOLDOWN_SECONDS:
                    remaining = DAILY_FREE_COOLDOWN_SECONDS - elapsed
                    await db.commit()
                    return False, remaining, current_bal

            await db.execute(
                """
                UPDATE users
                SET balance = balance + ?,
                    last_free_at = ?
                WHERE user_id = ?;
                """,
                (DAILY_FREE_CREDIT, now_ts, user_id),
            )
            await db.execute(
                """
                INSERT INTO transactions (user_id, amount, tx_type, note, created_at)
                VALUES (?, ?, ?, ?, ?);
                """,
                (user_id, DAILY_FREE_CREDIT, "daily_free", "24 soatlik bepul kredit", now_iso),
            )

            bal_cur = await db.execute(
                "SELECT balance FROM users WHERE user_id = ?;",
                (user_id,),
            )
            bal_row = await bal_cur.fetchone()
            new_balance = int(bal_row["balance"]) if bal_row else current_bal

            await db.commit()
            return True, 0, new_balance
        except Exception:
            await db.rollback()
            raise


async def get_referral_stats(
    user_id: int,
    db_path: str | Path | None = None,
) -> dict[str, int]:
    """Foydalanuvchining taklif qilgan odamlari soni va olgan referal kreditlarini qaytaradi."""
    target = Path(db_path) if db_path else DB_PATH
    async with aiosqlite.connect(target) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT referral_count, referral_earned FROM users WHERE user_id = ?;",
            (user_id,),
        )
        row = await cur.fetchone()
        if row:
            return {
                "invited_count": int(row["referral_count"] or 0),
                "earned_credits": int(row["referral_earned"] or 0),
            }

        ref_cur = await db.execute(
            "SELECT COUNT(*) AS cnt FROM users WHERE referred_by = ?;",
            (user_id,),
        )
        ref_row = await ref_cur.fetchone()
        cnt = int(ref_row["cnt"] or 0) if ref_row else 0
        return {"invited_count": cnt, "earned_credits": cnt * REFERRAL_BONUS}


async def add_file(
    user_id: int,
    kind: str,
    title: str,
    file_id: str,
    db_path: str | Path | None = None,
) -> int:
    """Yaratilgan faylning Telegram file_id ma'lumotini bazaga saqlaydi."""
    target = Path(db_path) if db_path else DB_PATH
    now_iso = _utc_now_iso()

    async with aiosqlite.connect(target) as db:
        await db.execute("PRAGMA foreign_keys=ON;")
        await db.execute("BEGIN IMMEDIATE;")
        try:
            await db.execute(
                """
                INSERT OR IGNORE INTO users (
                    user_id, username, balance, last_free_at, referred_by,
                    referral_count, referral_earned, is_banned, is_blocked, created_at
                )
                VALUES (?, NULL, ?, NULL, NULL, 0, 0, 0, 0, ?);
                """,
                (user_id, INITIAL_BALANCE, now_iso),
            )
            cursor = await db.execute(
                """
                INSERT INTO files (user_id, kind, title, file_id, created_at)
                VALUES (?, ?, ?, ?, ?);
                """,
                (user_id, kind.strip(), title.strip()[:250], file_id.strip(), now_iso),
            )
            row_id = int(cursor.lastrowid)
            await db.commit()
            return row_id
        except Exception:
            await db.rollback()
            raise


async def list_files(
    user_id: int,
    limit: int = 10,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Foydalanuvchining oxirgi yaratilgan fayllarini qaytaradi."""
    target = Path(db_path) if db_path else DB_PATH
    safe_limit = max(1, min(int(limit), 50))

    async with aiosqlite.connect(target) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT id, user_id, kind, title, file_id, created_at
            FROM files
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?;
            """,
            (user_id, safe_limit),
        )
        rows = await cursor.fetchall()
        return [
            {
                "id": int(r["id"]),
                "user_id": int(r["user_id"]),
                "kind": r["kind"],
                "title": r["title"],
                "file_id": r["file_id"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]


async def is_user_banned(
    user_id: int,
    db_path: str | Path | None = None,
) -> bool:
    """Foydalanuvchi bloklanganligini tekshiradi."""
    if is_admin(user_id):
        return False
    target = Path(db_path) if db_path else DB_PATH
    async with aiosqlite.connect(target) as db:
        cur = await db.execute(
            "SELECT is_banned FROM users WHERE user_id = ?;",
            (user_id,),
        )
        row = await cur.fetchone()
        return bool(row and int(row[0] or 0) == 1)


async def set_user_banned(
    user_id: int,
    banned: bool,
    db_path: str | Path | None = None,
) -> bool:
    """Foydalanuvchini bloklaydi yoki blokdan chiqaradi."""
    target = Path(db_path) if db_path else DB_PATH
    val = 1 if banned else 0
    async with aiosqlite.connect(target) as db:
        await db.execute("BEGIN IMMEDIATE;")
        try:
            cur = await db.execute(
                "UPDATE users SET is_banned = ? WHERE user_id = ?;",
                (val, user_id),
            )
            await db.commit()
            return cur.rowcount > 0
        except Exception:
            await db.rollback()
            raise


async def set_user_blocked(
    user_id: int,
    blocked: bool = True,
    db_path: str | Path | None = None,
) -> None:
    """Foydalanuvchi botni bloklaganligini (is_blocked) belgilaydi."""
    target = Path(db_path) if db_path else DB_PATH
    val = 1 if blocked else 0
    async with aiosqlite.connect(target) as db:
        await db.execute("BEGIN IMMEDIATE;")
        try:
            await db.execute(
                "UPDATE users SET is_blocked = ? WHERE user_id = ?;",
                (val, user_id),
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise


async def get_broadcast_targets(
    db_path: str | Path | None = None,
) -> list[int]:
    """Broadcast yuboriladigan faol foydalanuvchilar ro'yxati."""
    target = Path(db_path) if db_path else DB_PATH
    async with aiosqlite.connect(target) as db:
        cur = await db.execute(
            "SELECT user_id FROM users WHERE COALESCE(is_banned, 0) = 0 AND COALESCE(is_blocked, 0) = 0;"
        )
        rows = await cur.fetchall()
        return [int(r[0]) for r in rows]


async def get_stats(
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Admin /stats buyrug'i uchun umumiy statistikani yig'adi."""
    target = Path(db_path) if db_path else DB_PATH
    now_dt = datetime.now(timezone.utc)
    today_prefix = now_dt.strftime("%Y-%m-%d")
    seven_days_ago_iso = (now_dt - timedelta(days=7)).isoformat()

    async with aiosqlite.connect(target) as db:
        db.row_factory = aiosqlite.Row

        total_users_row = await (await db.execute("SELECT COUNT(*) AS cnt FROM users;")).fetchone()
        today_users_row = await (
            await db.execute(
                "SELECT COUNT(*) AS cnt FROM users WHERE created_at LIKE ?;",
                (f"{today_prefix}%",),
            )
        ).fetchone()
        week_users_row = await (
            await db.execute(
                "SELECT COUNT(*) AS cnt FROM users WHERE created_at >= ?;",
                (seven_days_ago_iso,),
            )
        ).fetchone()

        total_files_row = await (await db.execute("SELECT COUNT(*) AS cnt FROM files;")).fetchone()

        top_kinds_rows = await (
            await db.execute(
                """
                SELECT kind, COUNT(*) AS cnt
                FROM files
                GROUP BY kind
                ORDER BY cnt DESC, kind ASC
                LIMIT 5;
                """
            )
        ).fetchall()

        spent_row = await (
            await db.execute(
                "SELECT COALESCE(SUM(ABS(amount)), 0) AS total_spent FROM transactions WHERE amount < 0;"
            )
        ).fetchone()

        referrals_row = await (
            await db.execute("SELECT COUNT(*) AS cnt FROM users WHERE referred_by IS NOT NULL;")
        ).fetchone()

        top_referrers_rows = await (
            await db.execute(
                """
                SELECT user_id, username, referral_count, referral_earned
                FROM users
                WHERE referral_count > 0
                ORDER BY referral_count DESC, referral_earned DESC
                LIMIT 5;
                """
            )
        ).fetchall()

        return {
            "total_users": int(total_users_row["cnt"] or 0),
            "today_users": int(today_users_row["cnt"] or 0),
            "week_users": int(week_users_row["cnt"] or 0),
            "total_files": int(total_files_row["cnt"] or 0),
            "top_kinds": [(str(r["kind"]), int(r["cnt"])) for r in top_kinds_rows],
            "spent_credits": int(spent_row["total_spent"] or 0),
            "total_referrals": int(referrals_row["cnt"] or 0),
            "top_referrers": [
                {
                    "user_id": int(r["user_id"]),
                    "username": r["username"],
                    "referral_count": int(r["referral_count"] or 0),
                    "referral_earned": int(r["referral_earned"] or 0),
                }
                for r in top_referrers_rows
            ],
        }

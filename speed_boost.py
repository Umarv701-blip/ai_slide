import asyncio, glob, sqlite3
from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message

class FastResponseMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        if isinstance(event, CallbackQuery):
            asyncio.create_task(self._safe_answer(event))
        elif isinstance(event, Message) and event.chat:
            asyncio.create_task(self._safe_typing(event))
        return await handler(event, data)

    @staticmethod
    async def _safe_answer(cb):
        try:
            await cb.answer()
        except Exception:
            pass

    @staticmethod
    async def _safe_typing(msg):
        try:
            await msg.bot.send_chat_action(msg.chat.id, "typing")
        except Exception:
            pass

def apply_speed_boost(dp):
    for db_file in glob.glob("*.sqlite3") + glob.glob("*.db"):
        try:
            conn = sqlite3.connect(db_file)
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA cache_size=-10000;")
            conn.close()
        except Exception:
            pass
    dp.update.outer_middleware(FastResponseMiddleware())

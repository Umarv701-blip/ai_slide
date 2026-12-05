# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\middlewares.py
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from config import is_admin
from database import is_user_banned


class BanCheckMiddleware(BaseMiddleware):
    """Bloklangan foydalanuvchilarning so'rovlarini barcha handlerlarda to'xtatadi."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user is None:
            return await handler(event, data)

        user_id = int(user.id)
        if is_admin(user_id):
            return await handler(event, data)

        if await is_user_banned(user_id):
            if isinstance(event, Message):
                await event.answer("🚫 Siz botdan foydalanishdan bloklangansiz.")
            elif isinstance(event, CallbackQuery):
                await event.answer("🚫 Siz botdan foydalanishdan bloklangansiz.", show_alert=True)
            return None

        return await handler(event, data)
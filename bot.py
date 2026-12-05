from speed_boost import apply_speed_boost
from keep_alive import launch_24_7_protection
import asyncio
import logging
import os
import time
from typing import Any

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

import database as db
from config import BOT_TOKEN
from handlers import documents, extras, main_app, quiz
from middlewares import BanCheckMiddleware
from presentation.animated_outro import animated_outro_router
from presentation.pro_slide import pro_slide_router
from presentation.video_lesson import video_lesson_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger(__name__)

_STATE: dict[str, Any] = {
    "started_at": time.time(),
    "last_tg_ok": 0.0,
    "bot_username": "",
    "restarts": 0,
}


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.middleware(BanCheckMiddleware())
    dp.callback_query.middleware(BanCheckMiddleware())

    # 1. Asosiy menyu, /start, /menu, bekor qilish va asosiy ilovalar
    dp.include_router(main_app.router)
    # 2. Taqdimot va video modullari
    dp.include_router(pro_slide_router)
    dp.include_router(animated_outro_router)
    dp.include_router(video_lesson_router)
    # 3. Akademik hujjatlar, qo'shimcha vositalar va quiz
    dp.include_router(documents.router)
    dp.include_router(extras.router)
    dp.include_router(quiz.router)
    return dp


async def _start_health_server() -> web.AppRunner:
    async def health(_request: web.Request) -> web.Response:
        now = time.time()
        age = round(now - _STATE["last_tg_ok"], 1) if _STATE["last_tg_ok"] else None
        return web.json_response(
            {
                "status": "ok",
                "bot": _STATE["bot_username"],
                "uptime_sec": round(now - _STATE["started_at"], 1),
                "last_tg_ok_age_sec": age,
                "restarts": _STATE["restarts"],
            }
        )

    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "10000"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info("Health server ishga tushdi: http://0.0.0.0:%s/health", port)
    return runner


async def _watchdog(bot: Bot, polling_task: asyncio.Task[Any]) -> None:
    failures = 0
    while not polling_task.done():
        await asyncio.sleep(60)
        try:
            await asyncio.wait_for(bot.get_me(), timeout=20.0)
            _STATE["last_tg_ok"] = time.time()
            failures = 0
        except Exception as exc:  # noqa: BLE001
            failures += 1
            log.warning("Watchdog Telegram tekshiruvi muvaffaqiyatsiz (%s/3): %s", failures, exc)
            if failures >= 3:
                log.error("Watchdog: 3 marta ketma-ket uzilish, polling qayta ishga tushiriladi...")
                polling_task.cancel()
                return


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN topilmadi! .env yoki Render Environment Variables ni tekshiring.")

    await db.init_db()
    runner = await _start_health_server()

    try:
        while True:
            bot = Bot(
                token=BOT_TOKEN,
                default=DefaultBotProperties(parse_mode=ParseMode.HTML),
            )
            dp = build_dispatcher()
            janitor: asyncio.Task[Any] | None = None
            watchdog_task: asyncio.Task[Any] | None = None
            polling_task: asyncio.Task[Any] | None = None
            try:
                me = await bot.get_me()
                _STATE["bot_username"] = me.username or ""
                _STATE["last_tg_ok"] = time.time()
                used = dp.resolve_used_update_types()
                log.info("Bot ishga tushdi: @%s | allowed_updates=%s", me.username, used)

                await bot.delete_webhook(drop_pending_updates=False)
                janitor = asyncio.create_task(quiz.quiz_janitor(bot))
                polling_task = asyncio.create_task(
                    dp.start_polling(bot, allowed_updates=used, handle_signals=False)
                )
                watchdog_task = asyncio.create_task(_watchdog(bot, polling_task))
                await polling_task
            except asyncio.CancelledError:
                log.warning("Polling sikli qayta ishga tushirish uchun to'xtatildi.")
            except Exception:  # noqa: BLE001
                log.exception("Polling kutilmagan xato bilan to'xtadi, 5 soniyadan keyin qayta ulanadi...")
            finally:
                for t in (watchdog_task, janitor):
                    if t and not t.done():
                        t.cancel()
                await bot.session.close()

            _STATE["restarts"] += 1
            await asyncio.sleep(5)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Bot foydalanuvchi tomonidan to'xtatildi.")
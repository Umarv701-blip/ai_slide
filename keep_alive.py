import asyncio, logging, os, time, urllib.request
from aiohttp import web

logger = logging.getLogger("watchdog")
START_TIME, LAST_TG_OK = time.time(), True

async def _health_handler(r):
    return web.json_response({"status": "ok", "uptime_sec": int(time.time() - START_TIME), "telegram_ok": LAST_TG_OK})

async def _self_ping_loop():
    await asyncio.sleep(30)
    url = os.environ.get("RENDER_EXTERNAL_URL", "https://ai-slide.onrender.com").rstrip("/") + "/health"
    while True:
        try:
            await asyncio.to_thread(urllib.request.urlopen, url, timeout=15)
        except Exception:
            pass
        await asyncio.sleep(240)

async def _tg_watchdog_loop(bot):
    global LAST_TG_OK
    fails = 0
    while True:
        await asyncio.sleep(60)
        try:
            await asyncio.wait_for(bot.get_me(), timeout=20)
            LAST_TG_OK, fails = True, 0
        except Exception:
            fails += 1
            LAST_TG_OK = False
            if fails >= 3:
                os._exit(1)

def launch_24_7_protection(bot):
    asyncio.create_task(_self_ping_loop())
    asyncio.create_task(_tg_watchdog_loop(bot))
    logger.info("24/7 Self-Pinger va Watchdog faollashtirildi!")

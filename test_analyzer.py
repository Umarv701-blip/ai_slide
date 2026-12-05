import asyncio
import database as db
from ai.analyzer import analyze_topic

async def run_check() -> None:
    await db.init_db()
    try:
        res = await analyze_topic("Sun'iy intellekt ta'limda", "bakalavr", user_id=777001)
        print("KEYS_OK:", len(res.keys()), "TERMS:", len(res.get("terminlar", [])))
        res_cached = await analyze_topic("Sun'iy intellekt ta'limda", "bakalavr", user_id=777001)
        print("CACHE_SAME_TITLE:", res.get("mavzu_nomi") == res_cached.get("mavzu_nomi"))
    except Exception as exc:
        print("ERROR:", type(exc).__name__, exc)

    try:
        await analyze_topic("asdfghjkl qwer tyui", "bakalavr", user_id=777001)
    except ValueError as exc:
        print("INVALID_TOPIC_RAISED_VALUEERROR:", exc)

asyncio.run(run_check())

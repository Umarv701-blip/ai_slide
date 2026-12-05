import asyncio
import os
import traceback
import database as db
from ai.analyzer import analyze_topic


async def main() -> None:
    print("KEY_EXISTS:", bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")))
    await db.init_db()
    print("DB_READY")
    try:
        r1 = await analyze_topic("Sun'iy intellekt ta'limda", "bakalavr", user_id=777001)
        print("R1_OK:", r1.get("mavzu_nomi"))
        r2 = await analyze_topic("Sun'iy intellekt ta'limda", "bakalavr", user_id=777001)
        print("R2_CACHE_OK:", r1.get("mavzu_nomi") == r2.get("mavzu_nomi"))
    except Exception as exc:
        print("EXC:", type(exc).__name__, exc)
        traceback.print_exc()


asyncio.run(main())

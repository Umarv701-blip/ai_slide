import asyncio, traceback
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass
from ai.text_generator import generate_slides

async def main():
    topic = "O'zbekiston soliq tizimi va tasnifi"
    try:
        r = await generate_slides(
            mavzu=topic, muallif="Test", muassasa="", slayd_soni=7,
            tahlil_json={"mavzu": topic, "yonalish": "tizimli yoritish", "slayd_soni": 7},
            konsepsiya_json={"maqsad": topic, "tuzilma": "kirish, asosiy qismlar, xulosa"},
            tur="professional", daraja="bakalavr", user_id=1,
        )
        print("OK:", type(r).__name__, list(r.keys()) if isinstance(r, dict) else r)
    except Exception:
        traceback.print_exc()

asyncio.run(main())

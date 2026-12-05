from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import re
from typing import Any

from dotenv import load_dotenv

from ai.analyzer import _get_api_key, _get_gemini_model_name, _normalize_daraja
from ai.prompts.base import BASE_RULES

load_dotenv()

logger = logging.getLogger("ai_slide_bot.extras.social")

TELEGRAM_MAX_CHARS = 4096
INSTAGRAM_MAX_CHARS = 2200
YOUTUBE_TITLE_MAX_CHARS = 70
STORY_MIN_FRAMES = 4
STORY_MAX_FRAMES = 5
HOOKS_TARGET_COUNT = 3
YT_TITLES_TARGET_COUNT = 3

SOCIAL_SYSTEM_EXTRA: str = (
    "Siz o'zbek tilidagi kontent strategisiz. Matnlar platforma uslubiga mos, "
    "jonli va ortiqcha reklamasiz bo'lsin. Emoji me'yorida."
)

SOCIAL_USER_TEMPLATE: str = """MAVZU: {mavzu}  OHANG: {ohang}  TAHLIL: {tahlil_json}  KONSEPSIYA: {konsepsiya_json}
JSON:
{"telegram_post": "500-900 belgi, sarlavha + 2-3 qisqa abzas + oxirida savol yoki chaqiruv",
 "instagram_post": {"matn": "400-900 belgi (2200 dan oshmasin)", "heshteglar": ["8-12 ta"]},
 "instagram_story": [{"kadr": 1, "matn": "", "vizual": "", "stiker_goyasi": "so'rovnoma | savol | test | emoji slayder"}],
 "reels_hooklar": ["3 ta variant, dastlabki 3 soniyada aytiladigan jumla"],
 "youtube": {"sarlavhalar": ["3 ta variant, har biri 70 belgigacha"], "tavsif": "150-250 so'z; birinchi 2 qatorda asosiy mazmun; oxirida heshteglar"}}
Story 4-5 kadrdan iborat bo'lsin. Raqamlar faqat tahlildan. Hamma matn o'zbek tilida."""


class SocialContentError(Exception):
    """Ijtimoiy tarmoq kontentini yaratishda yuzaga keladigan xatolik."""


def _extract_json_text(raw_text: str) -> str:
    cleaned = (raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1].strip()
    return cleaned.strip()


def _normalize_tone(raw_tone: Any) -> str:
    val = str(raw_tone or "").strip().lower()
    if val in ("rasmiy", "formal", "official"):
        return "rasmiy"
    if val in ("ilhomlantiruvchi", "inspiring", "inspirational", "motivatsion"):
        return "ilhomlantiruvchi"
    return "samimiy"


def _trim_to_limit(text: str, max_chars: int) -> str:
    cleaned = (text or "").strip()
    if max_chars <= 0 or len(cleaned) <= max_chars:
        return cleaned
    cut = cleaned[: max_chars - 1].rstrip()
    last_space = cut.rfind(" ")
    if last_space > int(max_chars * 0.7):
        cut = cut[:last_space].rstrip()
    return f"{cut}…"


def _normalize_hashtags(raw_tags: Any, topic: str, min_count: int = 8, max_count: int = 12) -> list[str]:
    tags: list[str] = []
    seen: set[str] = set()
    if isinstance(raw_tags, list):
        for item in raw_tags:
            t = re.sub(r"[^\w\u0400-\u04FF']+", "", str(item or "").strip().lstrip("#"), flags=re.UNICODE)
            if not t:
                continue
            full = f"#{t}"
            low = full.lower()
            if low not in seen:
                seen.add(low)
                tags.append(full)
            if len(tags) >= max_count:
                break

    topic_words = [
        re.sub(r"[^\w\u0400-\u04FF]+", "", w, flags=re.UNICODE)
        for w in (topic or "").split()
        if len(re.sub(r"[^\w\u0400-\u04FF]+", "", w, flags=re.UNICODE)) >= 3
    ]
    fallbacks = (
        [f"#{w.lower()}" for w in topic_words]
        + [
            "#tahlil",
            "#yechim",
            "#bilim",
            "#rivojlanish",
            "#amaliyot",
            "#tajriba",
            "#xulosa",
            "#natija",
            "#strategiya",
            "#kelajak",
            "#ozbekiston",
            "#foydali",
        ]
    )
    for fb in fallbacks:
        if len(tags) >= min_count:
            break
        low = fb.lower()
        if low not in seen and len(fb) > 1:
            seen.add(low)
            tags.append(fb)

    return tags[:max_count]


def _normalize_sticker(raw_st: Any, idx: int) -> str:
    val = str(raw_st or "").strip().lower()
    val = val.replace("so'rovnoma", "sorovnoma").replace("so‘rovnoma", "sorovnoma")
    if "sorovnoma" in val or "poll" in val:
        return "so'rovnoma"
    if "savol" in val or "question" in val:
        return "savol"
    if "test" in val or "quiz" in val:
        return "test"
    if "slayder" in val or "slider" in val:
        return "emoji slayder"
    cycle = ["so'rovnoma", "savol", "test", "emoji slayder", "so'rovnoma"]
    return cycle[(idx - 1) % len(cycle)]


def _call_genai_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            temperature=0.45,
        ),
    )
    return getattr(response, "text", None) or ""


def _call_legacy_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str) -> str:
    import google.generativeai as genai_legacy

    genai_legacy.configure(api_key=api_key)
    model = genai_legacy.GenerativeModel(
        model_name=model_name,
        system_instruction=system_prompt,
        generation_config={
            "response_mime_type": "application/json",
            "temperature": 0.45,
        },
    )
    response = model.generate_content(user_prompt)
    return getattr(response, "text", None) or ""


async def _request_social_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise SocialContentError("GEMINI_API_KEY topilmadi.")
    model_name = _get_gemini_model_name()
    timeout_sec = float(os.environ.get("AI_TIMEOUT_SECONDS") or "90")

    try:
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_call_genai_sync, system_prompt, user_prompt, model_name, api_key),
            timeout=timeout_sec,
        )
    except ModuleNotFoundError:
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_call_legacy_sync, system_prompt, user_prompt, model_name, api_key),
            timeout=timeout_sec,
        )

    parsed = json.loads(_extract_json_text(raw_text))
    if not isinstance(parsed, dict):
        raise json.JSONDecodeError("Javob JSON obyekt emas.", raw_text, 0)
    return parsed


def _normalize_social_payload(raw: dict[str, Any], topic: str, tone: str) -> dict[str, Any]:
    # 1. Telegram post (<= 4096 belgi)
    tg_raw = str(raw.get("telegram_post") or "").strip()
    if not tg_raw:
        tg_raw = (
            f"{topic}: asosiy xulosalar\n\n"
            f"Mavzu doirasida tahlil qilingan asosiy jihatlar jarayonni aniqroq ko'rish va "
            f"amaliy yechimlarni tanlashga yordam beradi.\n\n"
            f"Natijalarni amaliyotda qo'llash bo'yicha qanday tajribangiz bor? Fikringizni izohda yozing."
        )
    telegram_post = _trim_to_limit(tg_raw, TELEGRAM_MAX_CHARS)

    # 2. Instagram post (<= 2200 belgi + 8-12 heshteg)
    ig_raw = raw.get("instagram_post") if isinstance(raw.get("instagram_post"), dict) else {}
    ig_matn_raw = str(ig_raw.get("matn") or "").strip()
    if not ig_matn_raw:
        ig_matn_raw = (
            f"{topic} haqida qisqa va tushunarli tahlil.\n\n"
            f"Asosiy e'tibor sabab-oqibat bog'liqligi va amaliy yechimlarga qaratilgan. "
            f"Qaysi jihat siz uchun eng dolzarb ko'rindi?"
        )
    ig_matn = _trim_to_limit(ig_matn_raw, INSTAGRAM_MAX_CHARS)
    ig_tags = _normalize_hashtags(ig_raw.get("heshteglar"), topic=topic, min_count=8, max_count=12)

    # 3. Instagram Story (4-5 kadr)
    raw_story = raw.get("instagram_story") if isinstance(raw_get := raw.get("instagram_story"), list) else []
    story_frames: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_story[:STORY_MAX_FRAMES], start=1):
        if not isinstance(item, dict):
            continue
        m_txt = _trim_to_limit(" ".join(str(item.get("matn") or "").strip().split()), 240)
        v_txt = " ".join(str(item.get("vizual") or "").strip().split())
        if not m_txt:
            m_txt = f"{topic} — {idx}-kadr: asosiy fikr va amaliy urg'u."
        if not v_txt:
            v_txt = f"Toza fon, aniq sarlavha va {idx}-bosqich belgisi"
        story_frames.append(
            {
                "kadr": idx,
                "matn": m_txt,
                "vizual": v_txt,
                "stiker_goyasi": _normalize_sticker(item.get("stiker_goyasi"), idx),
            }
        )

    default_story = [
        ("Diqqatni tortadigan kirish: mavzu nima uchun muhim?", "Katta sarlavha va kontrast fon", "so'rovnoma"),
        ("Asosiy muammo yoki og'riqli nuqta qayerda?", "Muammo bandlari yozilgan kartochka", "savol"),
        ("Amaliy yechim qanday ishlaydi?", "3 bosqichli sxema tasviri", "test"),
        ("Qisqa xulosa va kutiladigan natija", "Xulosa blokli sahifa", "emoji slayder"),
        ("Sizning fikringiz va keyingi qadam", "Chaqiruv matni va javob maydoni", "savol"),
    ]
    while len(story_frames) < STORY_MIN_FRAMES:
        k_num = len(story_frames) + 1
        d_m, d_v, d_s = default_story[(k_num - 1) % len(default_story)]
        story_frames.append(
            {
                "kadr": k_num,
                "matn": f"{topic} ({k_num}-kadr): {d_m}",
                "vizual": d_v,
                "stiker_goyasi": d_s,
            }
        )

    # 4. Reels hooklar (3 ta qisqa va ta'sirli jumla)
    raw_hooks = raw.get("reels_hooklar") if isinstance(raw.get("reels_hooklar"), list) else []
    hooks: list[str] = []
    for h in raw_hooks:
        h_clean = _trim_to_limit(" ".join(str(h or "").strip().split()), 120)
        if h_clean and h_clean not in hooks:
            hooks.append(h_clean)
        if len(hooks) >= HOOKS_TARGET_COUNT:
            break

    fallback_hooks = [
        f"{topic}da ko'pchilik yo'l qo'yadigan bitta xato nima?",
        f"{topic}ni 30 soniyada sodda tushuntiramiz!",
        f"{topic} bo'yicha eng muhim burilish nuqtasi qayerda?",
    ]
    for fh in fallback_hooks:
        if len(hooks) >= HOOKS_TARGET_COUNT:
            break
        if fh not in hooks:
            hooks.append(_trim_to_limit(fh, 120))

    # 5. YouTube (3 ta sarlavha <= 70 belgi + tavsif + heshteglar)
    yt_raw = raw.get("youtube") if isinstance(raw.get("youtube"), dict) else {}
    raw_titles = yt_raw.get("sarlavhalar") if isinstance(yt_raw.get("sarlavhalar"), list) else []
    yt_titles: list[str] = []
    for t in raw_titles:
        t_clean = _trim_to_limit(" ".join(str(t or "").strip().split()), YOUTUBE_TITLE_MAX_CHARS)
        if t_clean and t_clean not in yt_titles:
            yt_titles.append(t_clean)
        if len(yt_titles) >= YT_TITLES_TARGET_COUNT:
            break

    fallback_titles = [
        _trim_to_limit(f"{topic}: to'liq tahlil va xulosalar", YOUTUBE_TITLE_MAX_CHARS),
        _trim_to_limit(f"{topic} — amaliy yechimlar", YOUTUBE_TITLE_MAX_CHARS),
        _trim_to_limit(f"{topic} haqida muhim jihatlar", YOUTUBE_TITLE_MAX_CHARS),
    ]
    for ft in fallback_titles:
        if len(yt_titles) >= YT_TITLES_TARGET_COUNT:
            break
        if ft not in yt_titles:
            yt_titles.append(ft)

    yt_desc_raw = str(yt_raw.get("tavsif") or "").strip()
    if not yt_desc_raw:
        yt_desc_raw = (
            f"{topic} mavzusi bo'yicha tahliliy va amaliy sharh.\n"
            f"Ushbu videoda asosiy jihatlar, sabablar va amaliy yechimlar ko'rib chiqiladi.\n\n"
            f"Mavzu davomida asosiy tushunchalar, yuzaga keladigan qiyinchiliklar va ularni bartaraf etish "
            f"yo'llari izchil yoritiladi. Material o'rganuvchilar, mutaxassislar va mavzuga qiziquvchi "
            f"tomoshabinlar uchun tushunarli tartibda tayyorlangan.\n\n"
            + " ".join(ig_tags[:8])
        )
    yt_desc = _trim_to_limit(yt_desc_raw, TELEGRAM_MAX_CHARS - 200)

    return {
        "mavzu": topic,
        "ohang": tone,
        "telegram_post": telegram_post,
        "instagram_post": {
            "matn": ig_matn,
            "heshteglar": ig_tags,
        },
        "instagram_story": story_frames,
        "reels_hooklar": hooks[:HOOKS_TARGET_COUNT],
        "youtube": {
            "sarlavhalar": yt_titles[:YT_TITLES_TARGET_COUNT],
            "tavsif": yt_desc,
        },
    }


async def generate_social_content(
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    ohang: str = "samimiy",
    mavzu: str = "",
    daraja: str = "bakalavr",
) -> dict[str, Any]:
    """5 turdagi ijtimoiy tarmoq kontentini yaratadi va uzunlik cheklovlarini tekshiradi."""
    level = _normalize_daraja(daraja)
    tone = _normalize_tone(ohang)
    analysis = tahlil_json if isinstance(tahlil_json, dict) else {}
    concept = konsepsiya_json if isinstance(konsepsiya_json, dict) else {}
    topic = " ".join((mavzu or analysis.get("mavzu") or "Tanlangan mavzu").strip().split())

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{SOCIAL_SYSTEM_EXTRA}"
    user_prompt = (
        SOCIAL_USER_TEMPLATE.replace("{mavzu}", topic)
        .replace("{ohang}", tone)
        .replace("{tahlil_json}", json.dumps(analysis, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(concept, ensure_ascii=False, indent=2))
    )

    parsed = await _request_social_json(system_prompt, user_prompt)
    return _normalize_social_payload(parsed, topic=topic, tone=tone)


def format_social_platform_messages(social_data: dict[str, Any]) -> list[str]:
    """
    Har bir platformani alohida xabar sifatida va nusxalashga qulay <code> bloklari bilan qaytaradi.
    Barcha xabarlar Telegram limitiga (<= 4096 belgi) mos keladi.
    """
    topic = html.escape(str(social_data.get("mavzu") or "Ijtimoiy tarmoq").strip())
    tone = html.escape(str(social_data.get("ohang") or "samimiy").strip())

    # 1. Telegram post
    tg_txt = _trim_to_limit(str(social_data.get("telegram_post") or "").strip(), 3800)
    msg_tg = (
        f"📣 <b>Telegram post</b> — {topic} <i>(ohang: {tone})</i>\n\n"
        f"<code>{html.escape(tg_txt)}</code>"
    )

    # 2. Instagram post + heshteglar
    ig = social_data.get("instagram_post") if isinstance(social_data.get("instagram_post"), dict) else {}
    ig_matn = _trim_to_limit(str(ig.get("matn") or "").strip(), 2000)
    ig_tags = " ".join(str(t) for t in (ig.get("heshteglar") or []) if str(t).strip())
    ig_full = f"{ig_matn}\n\n{ig_tags}".strip()
    ig_full = _trim_to_limit(ig_full, INSTAGRAM_MAX_CHARS)
    msg_ig = (
        f"📸 <b>Instagram post</b> — {topic}\n\n"
        f"<code>{html.escape(ig_full)}</code>"
    )

    # 3. Instagram Story (4-5 kadr)
    stories = social_data.get("instagram_story") if isinstance(social_data.get("instagram_story"), list) else []
    st_lines: list[str] = []
    for idx, st in enumerate(stories, start=1):
        if not isinstance(st, dict):
            continue
        k = st.get("kadr", idx)
        st_lines.append(
            f"{k}-kadr: {st.get('matn', '')} | Vizual: {st.get('vizual', '')} | Stiker: {st.get('stiker_goyasi', '')}"
        )
    st_joined = _trim_to_limit("\n".join(st_lines), 3700)
    msg_story = (
        f"🎞 <b>Instagram Story ({len(stories)} kadr)</b> — {topic}\n\n"
        f"<code>{html.escape(st_joined)}</code>"
    )

    # 4. Reels hooklar
    hooks = social_data.get("reels_hooklar") if isinstance(social_data.get("reels_hooklar"), list) else []
    hooks_joined = _trim_to_limit(
        "\n".join(f"{i}. {h}" for i, h in enumerate(hooks, start=1)),
        3700,
    )
    msg_reels = (
        f"🎬 <b>Reels hooklar (ilk 3 soniya)</b> — {topic}\n\n"
        f"<code>{html.escape(hooks_joined)}</code>"
    )

    # 5. YouTube (sarlavhalar + tavsif)
    yt = social_data.get("youtube") if isinstance(social_data.get("youtube"), dict) else {}
    yt_titles = yt.get("sarlavhalar") if isinstance(yt.get("sarlavhalar"), list) else []
    yt_desc = str(yt.get("tavsif") or "").strip()
    yt_block = (
        "Sarlavhalar:\n"
        + "\n".join(f"{i}. {_trim_to_limit(str(t), YOUTUBE_TITLE_MAX_CHARS)}" for i, t in enumerate(yt_titles, start=1))
        + "\n\nTavsif:\n"
        + yt_desc
    )
    yt_block = _trim_to_limit(yt_block, 3700)
    msg_yt = (
        f"▶️ <b>YouTube</b> — {topic}\n\n"
        f"<code>{html.escape(yt_block)}</code>"
    )

    return [
        _trim_to_limit(msg_tg, TELEGRAM_MAX_CHARS),
        _trim_to_limit(msg_ig, TELEGRAM_MAX_CHARS),
        _trim_to_limit(msg_story, TELEGRAM_MAX_CHARS),
        _trim_to_limit(msg_reels, TELEGRAM_MAX_CHARS),
        _trim_to_limit(msg_yt, TELEGRAM_MAX_CHARS),
    ]

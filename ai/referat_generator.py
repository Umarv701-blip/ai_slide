# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\referat_generator.py
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from collections.abc import Awaitable, Callable
from typing import Any

from dotenv import load_dotenv

from ai.analyzer import _get_api_key, _get_gemini_model_name, _normalize_daraja
from ai.prompts.base import BASE_RULES
from ai.prompts.referat import (
    REFERAT_PLAN_SYSTEM_EXTRA,
    REFERAT_PLAN_USER_TEMPLATE,
    REFERAT_REFERENCES_SYSTEM_EXTRA,
    REFERAT_REFERENCES_USER_TEMPLATE,
    REFERAT_SECTION_SYSTEM_EXTRA,
    REFERAT_SECTION_USER_TEMPLATE,
)

load_dotenv()

logger = logging.getLogger("ai_slide_bot.referat_generator")

WORDS_PER_PAGE = 300
ALLOWED_PAGES: tuple[int, ...] = (10, 15, 20, 25)
SECTION_SHARES: dict[str, float] = {
    "kirish": 0.08,
    "bob1": 0.24,
    "bob2": 0.24,
    "bob3": 0.22,
    "bob4": 0.14,
    "xulosa": 0.06,
}
DEFAULT_SECTIONS: tuple[tuple[str, str, list[str]], ...] = (
    (
        "kirish",
        "Kirish",
        ["Mavzuning dolzarbligi", "Muammo va tadqiqot maqsadi", "Vazifalar", "Tadqiqot obyekti va predmeti"],
    ),
    (
        "bob1",
        "1-bob. Nazariy asoslar",
        ["Asosiy tushunchalar va kategoriyalar", "Nazariy yondashuvlar tahlili", "Ilmiy-metodik asoslar"],
    ),
    (
        "bob2",
        "2-bob. Amaliy tahlil",
        ["Joriy holat tahlili", "Statistik va empirik ko'rsatkichlar", "Soha dinamikasi"],
    ),
    (
        "bob3",
        "3-bob. Muammolar va yechimlar",
        ["Tizimli muammolarni aniqlash", "Amaliy yechimlar va mexanizmlar", "Samaradorlikni oshirish yo'llari"],
    ),
    (
        "bob4",
        "4-bob. O'zbekiston tajribasi va amaliy misollar",
        ["Milliy islohotlar va amaliyot", "Amaliy keys va natijalar", "Kelgusidagi ustuvor yo'nalishlar"],
    ),
    (
        "xulosa",
        "Xulosa",
        ["Asosiy nazariy va amaliy xulosalar", "Tavsiyalar"],
    ),
)


class ReferatGenerationError(Exception):
    """Referat yaratish bosqichlarida yuzaga keladigan xatolik."""


def _extract_json_text(raw_text: str) -> str:
    cleaned = (raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1].strip()
    return cleaned.strip()


def _call_genai_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str, temp: float = 0.4) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            temperature=temp,
        ),
    )
    return getattr(response, "text", None) or ""


def _call_legacy_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str, temp: float = 0.4) -> str:
    import google.generativeai as genai_legacy

    genai_legacy.configure(api_key=api_key)
    model = genai_legacy.GenerativeModel(
        model_name=model_name,
        system_instruction=system_prompt,
        generation_config={
            "response_mime_type": "application/json",
            "temperature": temp,
        },
    )
    response = model.generate_content(user_prompt)
    return getattr(response, "text", None) or ""


async def _request_json(system_prompt: str, user_prompt: str, temperature: float = 0.4) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise ReferatGenerationError("GEMINI_API_KEY topilmadi.")
    model_name = _get_gemini_model_name()
    timeout_sec = float(os.environ.get("AI_TIMEOUT_SECONDS") or "120")

    try:
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_call_genai_sync, system_prompt, user_prompt, model_name, api_key, temperature),
            timeout=timeout_sec,
        )
    except ModuleNotFoundError:
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_call_legacy_sync, system_prompt, user_prompt, model_name, api_key, temperature),
            timeout=timeout_sec,
        )

    parsed = json.loads(_extract_json_text(raw_text))
    if not isinstance(parsed, dict):
        raise json.JSONDecodeError("Javob JSON obyekt emas.", raw_text, 0)
    return parsed


def _validate_hajm_bet(hajm_bet: int) -> int:
    try:
        val = int(hajm_bet)
    except (TypeError, ValueError) as exc:
        raise ValueError("hajm_bet 10, 15, 20 yoki 25 bo'lishi kerak.") from exc
    if val not in ALLOWED_PAGES:
        raise ValueError("hajm_bet faqat 10, 15, 20 yoki 25 bet bo'lishi mumkin.")
    return val


def _target_words_for_sections(hajm_bet: int) -> dict[str, int]:
    total_words = hajm_bet * WORDS_PER_PAGE
    return {code: max(120, round(total_words * share)) for code, share in SECTION_SHARES.items()}


async def build_referat_plan(
    mavzu: str,
    daraja: str,
    hajm_bet: int,
    tahlil_json: dict[str, Any],
    konsepsiya_json: dict[str, Any],
) -> list[dict[str, Any]]:
    """(A) Referat rejasini tuzadi va har bo'lim uchun maqsad_soz ni belgilaydi."""
    pages = _validate_hajm_bet(hajm_bet)
    level = _normalize_daraja(daraja)
    total_words = pages * WORDS_PER_PAGE
    word_targets = _target_words_for_sections(pages)

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{REFERAT_PLAN_SYSTEM_EXTRA}"
    user_prompt = (
        REFERAT_PLAN_USER_TEMPLATE.replace("{mavzu}", mavzu.strip())
        .replace("{daraja}", level)
        .replace("{hajm_bet}", str(pages))
        .replace("{soz_soni}", str(total_words))
        .replace("{tahlil_json}", json.dumps(tahlil_json, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(konsepsiya_json, ensure_ascii=False, indent=2))
    )

    raw_plan: dict[str, Any] = {}
    for attempt in range(2):
        try:
            prompt_to_use = user_prompt if attempt == 0 else f"{user_prompt}\n\nFaqat JSON obyekt qaytaring."
            raw_plan = await _request_json(system_prompt, prompt_to_use, temperature=0.35)
            break
        except Exception as exc:
            if attempt == 1:
                logger.warning("Reja JSON xatosi (%s), standart akademik reja ishlatiladi.", exc)

    raw_sections = raw_plan.get("bolimlar") if isinstance(raw_plan.get("bolimlar"), list) else []
    by_code: dict[str, dict[str, Any]] = {}
    for item in raw_sections:
        if isinstance(item, dict):
            code = str(item.get("kod") or "").strip().lower()
            if code in SECTION_SHARES and code not in by_code:
                by_code[code] = item

    seen_topics: set[str] = set()
    final_sections: list[dict[str, Any]] = []
    for code, default_title, default_topics in DEFAULT_SECTIONS:
        src = by_code.get(code, {})
        title = str(src.get("sarlavha") or default_title).strip() or default_title
        raw_sub = src.get("tarkib") if isinstance(src.get("tarkib"), list) else default_topics
        unique_topics: list[str] = []
        for t in raw_sub:
            t_str = str(t or "").strip()
            norm_t = t_str.lower()
            if t_str and norm_t not in seen_topics:
                seen_topics.add(norm_t)
                unique_topics.append(t_str)
        if not unique_topics:
            unique_topics = list(default_topics)

        final_sections.append(
            {
                "kod": code,
                "sarlavha": title,
                "tarkib": unique_topics[:4],
                "maqsad_soz": word_targets[code],
            }
        )

    return final_sections


async def generate_referat_section(
    mavzu: str,
    daraja: str,
    section_plan: dict[str, Any],
    tahlil_json: dict[str, Any],
    konsepsiya_json: dict[str, Any],
    oldingi_qisqacha: str,
) -> dict[str, Any]:
    """(B) Bitta bo'lim matnini alohida so'rov bilan yaratadi."""
    level = _normalize_daraja(daraja)
    title = str(section_plan.get("sarlavha") or "Bo'lim").strip()
    topics = section_plan.get("tarkib") or []
    target_words = int(section_plan.get("maqsad_soz") or 400)

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{REFERAT_SECTION_SYSTEM_EXTRA}"
    user_prompt = (
        REFERAT_SECTION_USER_TEMPLATE.replace("{mavzu}", mavzu.strip())
        .replace("{bolim_sarlavha}", title)
        .replace("{tarkib}", json.dumps(topics, ensure_ascii=False))
        .replace("{tahlil_json}", json.dumps(tahlil_json, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(konsepsiya_json, ensure_ascii=False, indent=2))
        .replace("{oldingi_qisqacha}", oldingi_qisqacha or "Kirishdan avvalgi bo'lim yo'q.")
        .replace("{maqsad_soz}", str(target_words))
    )

    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            hint = "" if attempt == 0 else "\n\nFaqat to'g'ri JSON qaytaring: {\"matn\": [...], \"qisqacha\": \"...\"}."
            data = await _request_json(system_prompt, user_prompt + hint, temperature=0.45)
            paragraphs_raw = data.get("matn")
            if not isinstance(paragraphs_raw, list) or not paragraphs_raw:
                raise ReferatGenerationError(f"'{title}' bo'limida 'matn' ro'yxati bo'sh.")
            paragraphs = [str(p or "").strip() for p in paragraphs_raw if str(p or "").strip()]
            if not paragraphs:
                raise ReferatGenerationError(f"'{title}' bo'limida bo'sh bo'lmagan paragraf topilmadi.")
            summary = str(data.get("qisqacha") or "").strip()
            if not summary:
                summary = " ".join(paragraphs[-1].split()[:35])
            return {
                "kod": section_plan.get("kod", ""),
                "sarlavha": title,
                "tarkib": topics,
                "maqsad_soz": target_words,
                "matn": paragraphs,
                "qisqacha": summary,
            }
        except Exception as exc:
            last_exc = exc
            logger.warning("'%s' bo'limi %d-urinishda xato berdi: %s", title, attempt + 1, exc)
            await asyncio.sleep(0.5)

    raise ReferatGenerationError(f"'{title}' bo'limini yaratib bo'lmadi: {last_exc}")


async def generate_referat_references(mavzu: str, daraja: str) -> list[dict[str, Any]]:
    """(C) Mavzu bo'yicha 8-12 ta adabiyot ro'yxatini qaytaradi."""
    level = _normalize_daraja(daraja)
    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{REFERAT_REFERENCES_SYSTEM_EXTRA}"
    user_prompt = REFERAT_REFERENCES_USER_TEMPLATE.replace("{mavzu}", mavzu.strip())

    for attempt in range(2):
        try:
            prompt_to_use = user_prompt if attempt == 0 else f"{user_prompt}\n\nFaqat to'g'ri JSON obyekt qaytaring."
            data = await _request_json(system_prompt, prompt_to_use, temperature=0.25)
            refs_raw = data.get("adabiyotlar")
            if isinstance(refs_raw, list) and refs_raw:
                cleaned: list[dict[str, Any]] = []
                for item in refs_raw[:12]:
                    if not isinstance(item, dict):
                        continue
                    matn = str(item.get("matn") or item.get("nomi") or "").strip()
                    if not matn:
                        continue
                    turi = str(item.get("turi") or "kitob").strip()
                    tekshirish = bool(item.get("tekshirish_kerak", True))
                    cleaned.append(
                        {
                            "matn": matn,
                            "turi": turi,
                            "tekshirish_kerak": tekshirish,
                        }
                    )
                if len(cleaned) >= 8:
                    return cleaned
        except Exception as exc:
            logger.warning("Adabiyotlar %d-urinishda xato berdi: %s", attempt + 1, exc)

    raise ReferatGenerationError("Adabiyotlar ro'yxatini shakllantirib bo'lmadi.")


async def generate_referat(
    mavzu: str,
    muallif: str,
    muassasa: str,
    daraja: str,
    hajm_bet: int,
    tahlil_json: dict[str, Any],
    konsepsiya_json: dict[str, Any],
    on_progress: Callable[[int, int, str], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    """
    Referatni (A) reja, (B) har bir bo'lim alohida (oldingi qisqacha bilan) va (C) adabiyotlar bosqichlarida yaratadi.
    """
    cleaned_topic = " ".join((mavzu or "").strip().split())
    if len(cleaned_topic) < 2:
        raise ValueError("Mavzu matni juda qisqa yoki bo'sh.")

    pages = _validate_hajm_bet(hajm_bet)
    level = _normalize_daraja(daraja)

    plan = await build_referat_plan(
        mavzu=cleaned_topic,
        daraja=level,
        hajm_bet=pages,
        tahlil_json=tahlil_json,
        konsepsiya_json=konsepsiya_json,
    )

    total_sections = len(plan)
    completed_sections: list[dict[str, Any]] = []
    prev_summary = ""

    for idx, sec_plan in enumerate(plan, start=1):
        sec_result = await generate_referat_section(
            mavzu=cleaned_topic,
            daraja=level,
            section_plan=sec_plan,
            tahlil_json=tahlil_json,
            konsepsiya_json=konsepsiya_json,
            oldingi_qisqacha=prev_summary,
        )
        completed_sections.append(sec_result)
        prev_summary = sec_result["qisqacha"]
        if on_progress is not None:
            await on_progress(idx, total_sections, sec_result["sarlavha"])

    adabiyotlar = await generate_referat_references(mavzu=cleaned_topic, daraja=level)

    total_words = sum(
        len(" ".join(sec.get("matn") or []).split()) for sec in completed_sections
    )

    return {
        "mavzu": cleaned_topic,
        "muallif": (muallif or "Muallif ko'rsatilmagan").strip(),
        "muassasa": (muassasa or "Muassasa ko'rsatilmagan").strip(),
        "daraja": level,
        "hajm_bet": pages,
        "jami_soz": total_words,
        "bolimlar": completed_sections,
        "adabiyotlar": adabiyotlar,
        "ogohlantirish": "Adabiyotlarni mustaqil tekshiring",
    }

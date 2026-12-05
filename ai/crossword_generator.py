# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\crossword_generator.py
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any

from dotenv import load_dotenv

from ai.analyzer import _get_api_key, _get_gemini_model_name, _normalize_daraja
from ai.prompts.base import BASE_RULES
from ai.prompts.crossword import CROSSWORD_SYSTEM_EXTRA, CROSSWORD_USER_TEMPLATE

load_dotenv()

logger = logging.getLogger("ai_slide_bot.crossword_generator")

_STRICT_AZ_RE = re.compile(r"^[A-Z]{4,12}$")


class CrosswordGenerationError(Exception):
    """Krossvord so'zlarini yaratishda yuzaga keladigan xatolik."""


def _extract_json_text(raw_text: str) -> str:
    cleaned = (raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1].strip()
    return cleaned.strip()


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


async def _request_crossword_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise CrosswordGenerationError("GEMINI_API_KEY topilmadi.")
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


def _extract_terms_list(tahlil_json: dict[str, Any] | None) -> list[str]:
    if not isinstance(tahlil_json, dict):
        return []
    raw_terms = tahlil_json.get("terminlar")
    if isinstance(raw_terms, list):
        out: list[str] = []
        for t in raw_terms:
            if isinstance(t, dict):
                val = str(t.get("termin") or t.get("nomi") or "").strip()
            else:
                val = str(t or "").strip()
            if val:
                out.append(val)
        return out
    return []


def _sanitize_answer_word(raw_word: Any) -> str | None:
    s = str(raw_word or "").strip()
    if not s:
        return None
    if any(ch.isspace() or ch in "-'’`ʻʼ" for ch in s):
        return None
    upper = s.upper()
    if _STRICT_AZ_RE.match(upper):
        return upper
    return None


def _sanitize_clue(raw_clue: Any, answer_word: str) -> str:
    clue = " ".join(str(raw_clue or "").strip().split())
    if not clue:
        clue = "Mavzuga oid asosiy tushuncha"
    words = clue.split()
    if len(words) > 15:
        clue = " ".join(words[:15]).rstrip(".,;:")
    clue = re.sub(rf"\b{re.escape(answer_word)}\b", "___", clue, flags=re.IGNORECASE)
    return clue.strip()


async def generate_crossword_words(
    mavzu: str,
    daraja: str = "bakalavr",
    tahlil_json: dict[str, Any] | None = None,
    soz_soni: int = 12,
) -> list[dict[str, str]]:
    """
    Gemini'dan 10-15 ta A-Z (4-12 harf, probelsiz/tire/apostrofsiz) so'z va savol oladi.
    Katak joylashuvini tuzmaydi — faqat so'z va savollar ro'yxatini qaytaradi.
    """
    cleaned_topic = " ".join((mavzu or "").strip().split())
    if len(cleaned_topic) < 2:
        raise ValueError("Mavzu matni juda qisqa yoki bo'sh.")

    count = int(soz_soni)
    if not (10 <= count <= 15):
        raise ValueError("soz_soni 10 dan 15 gacha bo'lishi kerak.")

    level = _normalize_daraja(daraja)
    terms = _extract_terms_list(tahlil_json)

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{CROSSWORD_SYSTEM_EXTRA}"
    user_prompt = (
        CROSSWORD_USER_TEMPLATE.replace("{mavzu}", cleaned_topic)
        .replace("{daraja}", level)
        .replace("{terminlar}", json.dumps(terms, ensure_ascii=False))
        .replace("{soz_soni}", str(count))
    )

    raw_data = await _request_crossword_json(system_prompt, user_prompt)
    raw_items = raw_data.get("sozlar") if isinstance(raw_data.get("sozlar"), list) else []

    seen_words: set[str] = set()
    valid_entries: list[dict[str, str]] = []

    for item in raw_items:
        if not isinstance(item, dict):
            continue
        word = _sanitize_answer_word(item.get("javob"))
        if not word or word in seen_words:
            continue
        seen_words.add(word)
        clue = _sanitize_clue(item.get("savol"), word)
        valid_entries.append({"javob": word, "savol": clue})
        if len(valid_entries) >= count:
            break

    if not valid_entries:
        raise CrosswordGenerationError("Yaroqli (4-12 harfli, faqat A-Z) krossvord so'zlari qaytmadi.")

    return valid_entries

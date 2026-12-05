# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\analyzer.py
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any

from dotenv import load_dotenv

from ai.prompts.analysis import ANALYSIS_SYSTEM_EXTRA, ANALYSIS_USER_TEMPLATE
from ai.prompts.base import BASE_RULES
from database import get_recent_analysis, save_analysis

load_dotenv()

logger = logging.getLogger("ai_slide_bot.analyzer")

VALID_LEVELS: tuple[str, ...] = ("maktab", "bakalavr", "magistr")
REQUIRED_ANALYSIS_KEYS: tuple[str, ...] = (
    "yaroqli",
    "mavzu_nomi",
    "soha",
    "mazmuni",
    "dolzarbligi",
    "asosiy_muammo",
    "muammolar",
    "sabablar",
    "oqibatlar",
    "yechimlar",
    "kuchli_tomonlari",
    "zaif_tomonlari",
    "xalqaro_tajriba",
    "ozbekiston",
    "kelajak_tendensiyalari",
    "statistika",
    "terminlar",
    "kalit_sozlar",
    "bahsli_jihatlar",
    "mavzu_turi",
    "tijoriy_mi",
)


class AnalysisError(Exception):
    """Mavzu tahlilida foydalanuvchiga ko'rsatiladigan xatolik."""


def _normalize_daraja(daraja: str) -> str:
    """Kiruvchi darajani tekshiradi va normallashtiradi."""
    cleaned = (daraja or "").strip().lower()
    if cleaned not in VALID_LEVELS:
        raise ValueError(
            f"Noto'g'ri daraja: '{daraja}'. Ruxsat etilgan qiymatlar: maktab, bakalavr, magistr."
        )
    return cleaned


def _build_system_prompt(daraja: str) -> str:
    """BASE_RULES ichidagi {daraja} ni almashtirib yakuniy system prompt yasaydi."""
    base_rendered = BASE_RULES.replace("{daraja}", daraja)
    return f"{base_rendered}\n\n{ANALYSIS_SYSTEM_EXTRA}"


def _build_user_prompt(mavzu: str, daraja: str, extra_hint: str = "") -> str:
    """User prompt shablonidagi {mavzu} va {daraja} ni .replace() orqali almashtiradi."""
    prompt = ANALYSIS_USER_TEMPLATE.replace("{mavzu}", mavzu.strip()).replace("{daraja}", daraja)
    if extra_hint:
        prompt = f"{prompt}\n\nQo'shimcha talab: {extra_hint}"
    return prompt


def _extract_json_text(raw_text: str) -> str:
    """Javob matnidan markdown bloklarini olib tashlab, toza JSON satrni ajratadi."""
    cleaned = (raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1].strip()
    return cleaned.strip()


def _get_gemini_model_name() -> str:
    """Sozlamalardan Gemini model nomini oladi."""
    return (
        os.environ.get("AI_MODEL")
        or os.environ.get("GEMINI_MODEL")
        or "gemini-3.1-flash-lite"
    ).strip()


def _get_api_key() -> str:
    """GEMINI_API_KEY yoki GOOGLE_API_KEY qiymatini qaytaradi."""
    return (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()


def _call_genai_sdk_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str) -> str:
    """Yangi google-genai SDK orqali JSON javob oladi."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            temperature=0.4,
        ),
    )
    return getattr(response, "text", None) or ""


def _call_legacy_sdk_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str) -> str:
    """Eski google-generativeai SDK zaxira chaqiruvi."""
    import google.generativeai as genai_legacy

    genai_legacy.configure(api_key=api_key)
    model = genai_legacy.GenerativeModel(
        model_name=model_name,
        system_instruction=system_prompt,
        generation_config={
            "response_mime_type": "application/json",
            "temperature": 0.4,
        },
    )
    response = model.generate_content(user_prompt)
    return getattr(response, "text", None) or ""


async def _request_gemini_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    """Gemini API ga async so'rov yuboradi va JSON obyektga aylantiradi."""
    api_key = _get_api_key()
    if not api_key:
        raise AnalysisError("AI API kaliti topilmadi. .env faylida GEMINI_API_KEY ni kiriting.")

    model_name = _get_gemini_model_name()
    timeout_sec = float(os.environ.get("AI_TIMEOUT_SECONDS") or "90")

    raw_text = ""
    try:
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_call_genai_sdk_sync, system_prompt, user_prompt, model_name, api_key),
            timeout=timeout_sec,
        )
    except ModuleNotFoundError:
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_call_legacy_sdk_sync, system_prompt, user_prompt, model_name, api_key),
            timeout=timeout_sec,
        )

    json_str = _extract_json_text(raw_text)
    parsed = json.loads(json_str)
    if not isinstance(parsed, dict):
        raise json.JSONDecodeError("Javob JSON obyekt (dict) emas.", json_str, 0)
    return parsed


def _validate_analysis_payload(data: dict[str, Any]) -> tuple[bool, str]:
    """
    Tahlil JSON tuzilmasini tekshiradi.
    Qaytaradi: (is_valid, reason_if_invalid).
    """
    if "yaroqli" in data and data.get("yaroqli") is False:
        reason = str(data.get("sabab") or "Mavzu tahlil uchun yaroqsiz.").strip()
        return False, reason

    missing_keys = [key for key in REQUIRED_ANALYSIS_KEYS if key not in data]
    if missing_keys:
        return False, f"Majburiy kalitlar yetishmayapti: {', '.join(missing_keys)}"

    terminlar = data.get("terminlar")
    if not isinstance(terminlar, list) or len(terminlar) < 8:
        count = len(terminlar) if isinstance(terminlar, list) else 0
        return False, f"'terminlar' ro'yxatida kamida 8 ta element bo'lishi kerak (hozirda {count} ta)."

    ozbekiston = data.get("ozbekiston")
    if not isinstance(ozbekiston, dict):
        return False, "'ozbekiston' obyekti (dict) bo'lishi kerak."

    return True, ""


async def analyze_topic(
    mavzu: str,
    daraja: str = "bakalavr",
    user_id: int | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """
    Berilgan mavzu va daraja bo'yicha chuqur tahlil JSON'ini qaytaradi.
    24 soatlik kesh mavjud bo'lsa bazadan oladi; noto'g'ri/yaroqsiz mavzuda ValueError ko'taradi.
    """
    cleaned_topic = " ".join((mavzu or "").strip().split())
    if len(cleaned_topic) < 2:
        raise ValueError("Mavzu matni juda qisqa yoki bo'sh.")

    normalized_level = _normalize_daraja(daraja)

    if use_cache:
        cached = await get_recent_analysis(
            mavzu=cleaned_topic,
            daraja=normalized_level,
            user_id=user_id,
            max_age_hours=24,
        )
        if cached and isinstance(cached.get("tahlil"), dict):
            logger.info("Tahlil keshdan olindi (id=%s, daraja=%s)", cached.get("id"), normalized_level)
            return cached["tahlil"]

    system_prompt = _build_system_prompt(normalized_level)
    user_prompt = _build_user_prompt(cleaned_topic, normalized_level)

    last_json_err: Exception | None = None
    data: dict[str, Any] | None = None

    for attempt in range(2):
        try:
            current_user_prompt = (
                user_prompt
                if attempt == 0
                else _build_user_prompt(
                    cleaned_topic,
                    normalized_level,
                    extra_hint=(
                        "Faqat bitta to'g'ri JSON obyekt qaytaring, barcha majburiy kalitlarni kiriting "
                        "va 'terminlar' ro'yxatida kamida 10 ta termin bo'lsin."
                    ),
                )
            )
            data = await _request_gemini_json(system_prompt, current_user_prompt)
            last_json_err = None
            break
        except json.JSONDecodeError as exc:
            last_json_err = exc
            logger.warning("JSON parse xatosi (urinish %s/2): %s", attempt + 1, exc)

    if data is None:
        raise AnalysisError(
            "AI javobini JSON formatida o'qib bo'lmadi. Iltimos, mavzuni qayta yuboring."
        ) from last_json_err

    if "yaroqli" in data and data.get("yaroqli") is False:
        reason = str(data.get("sabab") or "Mavzu tahlil uchun yaroqsiz.").strip()
        raise ValueError(reason)

    is_ok, reason = _validate_analysis_payload(data)
    if not is_ok:
        logger.warning("Tahlil JSON to'liq emas (%s), qayta so'ralmoqda...", reason)
        retry_prompt = _build_user_prompt(
            cleaned_topic,
            normalized_level,
            extra_hint=(
                f"Avvalgi javobda kamchilik bor edi: {reason}. "
                "Barcha majburiy kalitlarni to'ldiring va 'terminlar' da 10-12 ta termin bering."
            ),
        )
        try:
            data = await _request_gemini_json(system_prompt, retry_prompt)
        except json.JSONDecodeError as exc:
            raise AnalysisError(
                "AI javobi qayta so'rovda ham noto'g'ri formatda qaytdi."
            ) from exc

        if "yaroqli" in data and data.get("yaroqli") is False:
            bad_reason = str(data.get("sabab") or "Mavzu tahlil uchun yaroqsiz.").strip()
            raise ValueError(bad_reason)

        is_ok_retry, reason_retry = _validate_analysis_payload(data)
        if not is_ok_retry:
            raise AnalysisError(
                f"Tahlil natijasi talabga javob bermadi: {reason_retry}"
            )

    data["yaroqli"] = True
    await save_analysis(
        mavzu=cleaned_topic,
        daraja=normalized_level,
        tahlil_json=data,
        konsepsiya_json=None,
        user_id=user_id,
    )
    return data

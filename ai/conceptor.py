# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\conceptor.py
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any

from dotenv import load_dotenv

from ai.analyzer import AnalysisError, _get_api_key, _get_gemini_model_name, _normalize_daraja, analyze_topic
from ai.prompts.base import BASE_RULES
from ai.prompts.concept import CONCEPT_SYSTEM_EXTRA, CONCEPT_USER_TEMPLATE
from database import get_recent_analysis, save_analysis

load_dotenv()

logger = logging.getLogger("ai_slide_bot.conceptor")

REQUIRED_CONCEPT_KEYS: tuple[str, ...] = (
    "format",
    "sarlavha",
    "maqasad",
    "bolimlar",
    "xulosa_yo_nalishi",
    "kalit_terminlar",
)


class ConceptError(Exception):
    """Konsepsiya yaratishda yuzaga keladigan xatolik."""


def _build_concept_system_prompt(daraja: str) -> str:
    base_rendered = BASE_RULES.replace("{daraja}", daraja)
    return f"{base_rendered}\n\n{CONCEPT_SYSTEM_EXTRA}"


def _build_concept_user_prompt(
    vazifa: str,
    daraja: str,
    tahlil_json: dict[str, Any],
    extra_hint: str = "",
) -> str:
    tahlil_str = json.dumps(tahlil_json, ensure_ascii=False, indent=2)
    prompt = (
        CONCEPT_USER_TEMPLATE.replace("{vazifa}", vazifa.strip())
        .replace("{daraja}", daraja)
        .replace("{tahlil_json}", tahlil_str)
    )
    if extra_hint:
        prompt = f"{prompt}\n\nQo'shimcha talab: {extra_hint}"
    return prompt


def _extract_json_text(raw_text: str) -> str:
    cleaned = (raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1].strip()
    return cleaned.strip()


def _call_genai_concept_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str) -> str:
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


def _call_legacy_concept_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str) -> str:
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


async def _request_concept_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise ConceptError("AI API kaliti topilmadi. .env faylida GEMINI_API_KEY ni kiriting.")

    model_name = _get_gemini_model_name()
    timeout_sec = float(os.environ.get("AI_TIMEOUT_SECONDS") or "90")

    try:
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_call_genai_concept_sync, system_prompt, user_prompt, model_name, api_key),
            timeout=timeout_sec,
        )
    except ModuleNotFoundError:
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_call_legacy_concept_sync, system_prompt, user_prompt, model_name, api_key),
            timeout=timeout_sec,
        )

    parsed = json.loads(_extract_json_text(raw_text))
    if not isinstance(parsed, dict):
        raise json.JSONDecodeError("Konsepsiya JSON obyekt (dict) emas.", raw_text, 0)
    return parsed


def _validate_concept_payload(data: dict[str, Any]) -> tuple[bool, str]:
    if data.get("mos_emas") is True:
        return False, str(data.get("sabab") or "Vazifaga mos kelmadi.").strip()

    missing = [k for k in REQUIRED_CONCEPT_KEYS if k not in data]
    if missing:
        return False, f"Yetishmayotgan kalitlar: {', '.join(missing)}"

    bolimlar = data.get("bolimlar")
    if not isinstance(bolimlar, list) or len(bolimlar) < 3:
        return False, "'bolimlar' ro'yxatida kamida 3 ta bo'lim bo'lishi kerak."

    return True, ""


async def generate_concept(
    mavzu: str,
    vazifa: str = "taqdimot",
    daraja: str = "bakalavr",
    user_id: int | None = None,
    tahlil_json: dict[str, Any] | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """
    Mavzu va vazifa (format) bo'yicha konsepsiya JSON yaratadi.
    Agar keshda shu formatdagi konsepsiya mavjud bo'lsa, qayta chaqirmasdan qaytaradi.
    """
    cleaned_topic = " ".join((mavzu or "").strip().split())
    cleaned_task = (vazifa or "taqdimot").strip().lower()
    if len(cleaned_topic) < 2:
        raise ValueError("Mavzu matni juda qisqa yoki bo'sh.")

    normalized_level = _normalize_daraja(daraja)

    cached = None
    if use_cache:
        cached = await get_recent_analysis(
            mavzu=cleaned_topic,
            daraja=normalized_level,
            user_id=user_id,
            max_age_hours=24,
        )
        if cached and isinstance(cached.get("konsepsiya"), dict):
            existing_concept = cached["konsepsiya"]
            if str(existing_concept.get("format", "")).strip().lower() == cleaned_task:
                logger.info("Konsepsiya keshdan olindi (id=%s, format=%s)", cached.get("id"), cleaned_task)
                return existing_concept

    analysis_data = tahlil_json
    if analysis_data is None and cached and isinstance(cached.get("tahlil"), dict):
        analysis_data = cached["tahlil"]
    if analysis_data is None:
        try:
            analysis_data = await analyze_topic(
                mavzu=cleaned_topic,
                daraja=normalized_level,
                user_id=user_id,
                use_cache=use_cache,
            )
        except AnalysisError as exc:
            raise ConceptError(str(exc)) from exc

    system_prompt = _build_concept_system_prompt(normalized_level)
    user_prompt = _build_concept_user_prompt(cleaned_task, normalized_level, analysis_data)

    data: dict[str, Any] | None = None
    for attempt in range(2):
        try:
            prompt_to_send = (
                user_prompt
                if attempt == 0
                else _build_concept_user_prompt(
                    cleaned_task,
                    normalized_level,
                    analysis_data,
                    extra_hint="Faqat bitta to'g'ri JSON obyekt qaytaring va barcha majburiy kalitlarni kiriting.",
                )
            )
            data = await _request_concept_json(system_prompt, prompt_to_send)
            break
        except json.JSONDecodeError as exc:
            if attempt == 1:
                raise ConceptError("Konsepsiya JSON formatida qaytmadi.") from exc

    assert data is not None
    if data.get("mos_emas") is True:
        raise ValueError(str(data.get("sabab") or "Mavzu ushbu vazifaga mos emas."))

    is_ok, reason = _validate_concept_payload(data)
    if not is_ok:
        raise ConceptError(f"Konsepsiya tuzilmasi to'liq emas: {reason}")

    data["mos_emas"] = False
    data["format"] = cleaned_task

    await save_analysis(
        mavzu=cleaned_topic,
        daraja=normalized_level,
        tahlil_json=analysis_data,
        konsepsiya_json=data,
        user_id=user_id,
    )
    return data

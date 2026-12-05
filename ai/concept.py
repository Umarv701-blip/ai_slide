# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\concept.py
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
from ai.prompts.concept import CONCEPT_SYSTEM_EXTRA, CONCEPT_USER_TEMPLATE
from database import get_recent_analysis, save_analysis

load_dotenv()

logger = logging.getLogger("ai_slide_bot.concept")

ZANJIR_BOGINLARI: tuple[str, ...] = (
    "muammo",
    "sabab",
    "tasir",
    "yechim",
    "natija",
    "kelajak",
)

REQUIRED_CONCEPT_KEYS: tuple[str, ...] = (
    "bosh_tezis",
    "zanjir",
    "asosiy_xulosa",
    "kalit_raqamlar",
    "yagona_terminlar",
    "ohang",
)


class ConceptBuildError(Exception):
    """Yagona konsepsiya zanjirini qurishda yuzaga keladigan xatolik."""


def _build_system_prompt(daraja: str) -> str:
    base_rendered = BASE_RULES.replace("{daraja}", daraja)
    return f"{base_rendered}\n\n{CONCEPT_SYSTEM_EXTRA}"


def _build_user_prompt(tahlil: dict[str, Any], daraja: str, extra_hint: str = "") -> str:
    tahlil_str = json.dumps(tahlil, ensure_ascii=False, indent=2)
    prompt = CONCEPT_USER_TEMPLATE.replace("{tahlil_json}", tahlil_str).replace("{daraja}", daraja)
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
            temperature=0.35,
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
            "temperature": 0.35,
        },
    )
    response = model.generate_content(user_prompt)
    return getattr(response, "text", None) or ""


async def _request_concept_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise ConceptBuildError("AI API kaliti topilmadi. .env faylida GEMINI_API_KEY ni kiriting.")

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
        raise json.JSONDecodeError("Javob JSON obyekt (dict) emas.", raw_text, 0)
    return parsed


def _normalize_and_validate_concept(data: dict[str, Any]) -> tuple[bool, str, dict[str, Any]]:
    missing_keys = [k for k in REQUIRED_CONCEPT_KEYS if k not in data]
    if missing_keys:
        return False, f"Majburiy kalitlar yetishmayapti: {', '.join(missing_keys)}", data

    zanjir = data.get("zanjir")
    if not isinstance(zanjir, dict):
        return False, "'zanjir' obyekti (dict) bo'lishi kerak.", data

    missing_links = [link for link in ZANJIR_BOGINLARI if link not in zanjir or not isinstance(zanjir.get(link), dict)]
    if missing_links:
        return False, f"Zanjirning quyidagi bo'g'inlari yetishmayapti: {', '.join(missing_links)}", data

    normalized_links: dict[str, dict[str, str]] = {}
    for link in ZANJIR_BOGINLARI:
        raw_node = zanjir[link]
        sarlavha = str(raw_node.get("sarlavha") or "").strip()
        mazmun = str(raw_node.get("mazmun") or "").strip()
        if not sarlavha or not mazmun:
            return False, f"'{link}' bo'g'inida 'sarlavha' yoki 'mazmun' bo'sh.", data
        normalized_links[link] = {
            "sarlavha": sarlavha,
            "mazmun": mazmun,
        }

    kalit_raqamlar = data.get("kalit_raqamlar")
    if not isinstance(kalit_raqamlar, list):
        kalit_raqamlar = []

    yagona_terminlar = data.get("yagona_terminlar")
    if not isinstance(yagona_terminlar, list):
        yagona_terminlar = []

    ohang_raw = str(data.get("ohang") or "akademik").strip().lower()
    if "ilhom" in ohang_raw:
        ohang = "ilhomlantiruvchi"
    elif "amaliy" in ohang_raw:
        ohang = "amaliy"
    else:
        ohang = "akademik"

    normalized: dict[str, Any] = {
        "bosh_tezis": str(data.get("bosh_tezis") or "").strip(),
        "zanjir": normalized_links,
        "asosiy_xulosa": str(data.get("asosiy_xulosa") or "").strip(),
        "kalit_raqamlar": kalit_raqamlar,
        "yagona_terminlar": yagona_terminlar,
        "ohang": ohang,
    }
    if not normalized["bosh_tezis"] or not normalized["asosiy_xulosa"]:
        return False, "'bosh_tezis' yoki 'asosiy_xulosa' bo'sh.", normalized

    return True, "", normalized


async def build_concept(
    tahlil: dict[str, Any],
    daraja: str = "bakalavr",
    user_id: int | None = None,
    mavzu: str | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """
    Tahlil JSON'idan 6 bo'g'inli (muammo, sabab, tasir, yechim, natija, kelajak)
    yagona konsepsiya zanjirini quradi va analyses.konsepsiya_json ga saqlaydi.
    """
    if not isinstance(tahlil, dict) or not tahlil:
        raise ValueError("tahlil_json bo'sh bo'lmagan dict bo'lishi kerak.")

    normalized_level = _normalize_daraja(daraja)
    topic_name = (
        " ".join(str(mavzu or tahlil.get("mavzu_nomi") or tahlil.get("mavzu") or "").strip().split())
        or "akademik_mavzu"
    )

    if use_cache and topic_name != "akademik_mavzu":
        cached = await get_recent_analysis(
            mavzu=topic_name,
            daraja=normalized_level,
            user_id=user_id,
            max_age_hours=24,
        )
        if cached and isinstance(cached.get("konsepsiya"), dict):
            ok_cached, _, norm_cached = _normalize_and_validate_concept(cached["konsepsiya"])
            if ok_cached:
                logger.info("Yagona konsepsiya keshdan olindi (mavzu=%s, daraja=%s)", topic_name, normalized_level)
                return norm_cached

    system_prompt = _build_system_prompt(normalized_level)
    user_prompt = _build_user_prompt(tahlil, normalized_level)

    raw_data: dict[str, Any] | None = None
    for attempt in range(2):
        try:
            prompt_to_send = (
                user_prompt
                if attempt == 0
                else _build_user_prompt(
                    tahlil,
                    normalized_level,
                    extra_hint=(
                        "Faqat bitta to'g'ri JSON obyekt qaytaring va zanjirning barcha 6 bo'g'inini "
                        "(muammo, sabab, tasir, yechim, natija, kelajak) to'liq to'ldiring."
                    ),
                )
            )
            raw_data = await _request_concept_json(system_prompt, prompt_to_send)
            break
        except json.JSONDecodeError as exc:
            if attempt == 1:
                raise ConceptBuildError("Konsepsiya javobi JSON formatida qaytmadi.") from exc

    assert raw_data is not None
    is_ok, reason, concept_result = _normalize_and_validate_concept(raw_data)
    if not is_ok:
        retry_prompt = _build_user_prompt(
            tahlil,
            normalized_level,
            extra_hint=f"Avvalgi javobdagi kamchilikni tuzating: {reason}. Barcha 6 bo'g'inni kiriting.",
        )
        try:
            retry_raw = await _request_concept_json(system_prompt, retry_prompt)
            is_ok_retry, reason_retry, concept_result = _normalize_and_validate_concept(retry_raw)
            if not is_ok_retry:
                raise ConceptBuildError(f"Konsepsiya zanjiri talabga javob bermadi: {reason_retry}")
        except json.JSONDecodeError as exc:
            raise ConceptBuildError("Qayta so'rovda ham JSON formati buzildi.") from exc

    await save_analysis(
        mavzu=topic_name,
        daraja=normalized_level,
        tahlil_json=tahlil,
        konsepsiya_json=concept_result,
        user_id=user_id,
    )
    return concept_result

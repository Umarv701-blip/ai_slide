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
from ai.prompts.image import (
    IMAGE_MODE1_USER_TEMPLATE,
    IMAGE_MODE2_USER_TEMPLATE,
    IMAGE_SYSTEM_EXTRA,
)

load_dotenv()

logger = logging.getLogger("ai_slide_bot.image_prompt_generator")

DEFAULT_NEGATIVE_1 = "text, letters, watermark, logo, blurry, distorted, extra fingers"
DEFAULT_NEGATIVE_2 = "text, letters, numbers, watermark, logo, blurry"

FIVE_TYPES_ORDER: tuple[tuple[str, str], ...] = (
    ("muqova", "Taqdimot muqovasi"),
    ("konsepsiya", "Asosiy konsepsiya"),
    ("infografik", "Infografik/tizimli vizual"),
    ("futuristik", "Futuristik/konseptual tasvir"),
    ("yakuniy", "Yakuniy slayd"),
)


class ImagePromptGenerationError(Exception):
    """AI rasm promptlarini yaratishda xatolik."""


def _normalize_ratio(nisbat: str) -> str:
    raw = (nisbat or "").strip()
    return raw if raw in ("16:9", "1:1", "9:16") else "16:9"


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
            temperature=0.5,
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
            "temperature": 0.5,
        },
    )
    response = model.generate_content(user_prompt)
    return getattr(response, "text", None) or ""


async def _request_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise ImagePromptGenerationError("GEMINI_API_KEY topilmadi.")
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


def _ensure_no_text_suffix(prompt_en: str) -> str:
    base = " ".join((prompt_en or "").strip().split())
    if not base:
        return "photorealistic scene, cinematic lighting, high detail, depth of field, clean composition, no text, no watermark"
    low = base.lower()
    if "no text" not in low and "without text" not in low:
        base = f"{base}, no text, no letters, no watermark"
    return base


async def generate_image_prompts(
    rejim: str | int = 1,
    tavsif: str = "",
    mavzu: str = "",
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    nisbat: str = "16:9",
    daraja: str = "bakalavr",
) -> dict[str, Any]:
    """
    1-rejim (foydalanuvchi tavsifi) yoki 2-rejim ("Loyiha rasmlari" - 5 ta prompt paketi)
    uchun inglizcha rasm promptlarini qaytaradi.
    """
    ratio = _normalize_ratio(nisbat)
    level = _normalize_daraja(daraja)
    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{IMAGE_SYSTEM_EXTRA}"

    mode_str = str(rejim).strip().lower()
    is_mode_two = mode_str in ("2", "loyiha", "loyiha_rasmlari", "loyiha rasmlari", "package", "paket")

    if not is_mode_two:
        desc = " ".join((tavsif or mavzu or "").strip().split())
        if len(desc) < 2:
            raise ValueError("Rasm uchun tavsif yoki mavzu kiritilmagan.")
        user_prompt = (
            IMAGE_MODE1_USER_TEMPLATE.replace("{tavsif}", desc)
            .replace("{nisbat}", ratio)
        )
        data = await _request_json(system_prompt, user_prompt)
        prompt_en = _ensure_no_text_suffix(str(data.get("prompt_en") or ""))
        neg_prompt = str(data.get("negative_prompt") or DEFAULT_NEGATIVE_1).strip() or DEFAULT_NEGATIVE_1
        style = str(data.get("uslub") or "photorealistic, cinematic lighting").strip()
        return {
            "rejim": 1,
            "nisbat": ratio,
            "prompt_en": prompt_en,
            "negative_prompt": neg_prompt,
            "uslub": style,
        }

    topic = " ".join((mavzu or tavsif or "").strip().split())
    if len(topic) < 2:
        raise ValueError("2-rejim uchun loyiha mavzusi kiritilmagan.")

    concept_data = konsepsiya_json if isinstance(konsepsiya_json, dict) else {}
    _ = tahlil_json  # Kirish parametrlari bilan moslik uchun qabul qilinadi

    user_prompt = (
        IMAGE_MODE2_USER_TEMPLATE.replace("{mavzu}", topic)
        .replace("{konsepsiya_json}", json.dumps(concept_data, ensure_ascii=False, indent=2))
    )
    data = await _request_json(system_prompt, user_prompt)
    raw_list = data.get("promptlar") if isinstance(data.get("promptlar"), list) else []

    items_out: list[dict[str, str]] = []
    for idx, (p_type, p_label) in enumerate(FIVE_TYPES_ORDER):
        matched: dict[str, Any] = {}
        for item in raw_list:
            if isinstance(item, dict) and str(item.get("tur") or "").strip().lower() == p_type:
                matched = item
                break
        if not matched and idx < len(raw_list) and isinstance(raw_list[idx], dict):
            matched = raw_list[idx]

        fallback_p = (
            f"Wide composition representing {topic} for {p_label.lower()}, photorealistic, "
            f"cinematic lighting, high detail, depth of field, clean composition, no text, no watermark"
        )
        p_en = _ensure_no_text_suffix(str(matched.get("prompt_en") or fallback_p))
        neg_p = str(matched.get("negative_prompt") or DEFAULT_NEGATIVE_2).strip() or DEFAULT_NEGATIVE_2
        p_ratio = _normalize_ratio(str(matched.get("nisbat") or ratio))
        p_style = str(matched.get("uslub") or "photorealistic, clean composition").strip()

        items_out.append(
            {
                "tur": p_type,
                "nomi": p_label,
                "prompt_en": p_en,
                "negative_prompt": neg_p,
                "nisbat": p_ratio,
                "uslub": p_style,
            }
        )

    return {
        "rejim": 2,
        "mavzu": topic,
        "nisbat": ratio,
        "promptlar": items_out,
    }

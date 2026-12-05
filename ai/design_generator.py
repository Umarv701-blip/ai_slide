# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\design_generator.py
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
from ai.prompts.design import DESIGN_SYSTEM_EXTRA, DESIGN_USER_TEMPLATE
from presentation.themes import (
    ALLOWED_FONTS,
    contrast_ratio,
    ensure_contrasting_text,
    is_valid_hex,
    normalize_hex,
    select_theme,
)

load_dotenv()

logger = logging.getLogger("ai_slide_bot.design_generator")


def _extract_json_text(raw_text: str) -> str:
    cleaned = (raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1].strip()
    return cleaned.strip()


def _call_genai_design_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            temperature=0.3,
        ),
    )
    return getattr(response, "text", None) or ""


def _call_legacy_design_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str) -> str:
    import google.generativeai as genai_legacy

    genai_legacy.configure(api_key=api_key)
    model = genai_legacy.GenerativeModel(
        model_name=model_name,
        system_instruction=system_prompt,
        generation_config={
            "response_mime_type": "application/json",
            "temperature": 0.3,
        },
    )
    response = model.generate_content(user_prompt)
    return getattr(response, "text", None) or ""


def _validate_and_merge_design(candidate: Any, fallback_preset: dict[str, Any]) -> dict[str, Any]:
    """
    Maxsus dizayn javobini tekshiradi:
    - HEX ranglar to'g'rimi
    - shriftlar ALLOWED_FONTS ichidami
    - matn va fon kontrasti >= 4.5:1 mi
    Yaroqsiz bo'lsa fallback_preset qiymatlari bilan xavfsiz to'ldiradi.
    """
    if not isinstance(candidate, dict):
        return dict(fallback_preset)

    base_colors = fallback_preset["ranglar"]
    cand_colors = candidate.get("ranglar") if isinstance(candidate.get("ranglar"), dict) else {}

    color_keys = ("asosiy", "ikkilamchi", "fon", "matn", "urgu")
    for k in color_keys:
        if k not in cand_colors or not is_valid_hex(cand_colors.get(k)):
            return dict(fallback_preset)

    fon_hex = normalize_hex(cand_colors["fon"], base_colors["fon"])
    matn_hex = normalize_hex(cand_colors["matn"], base_colors["matn"])
    if contrast_ratio(matn_hex, fon_hex) < 4.5:
        fixed_matn = ensure_contrasting_text(matn_hex, fon_hex, min_ratio=4.5)
        if contrast_ratio(fixed_matn, fon_hex) < 4.5:
            return dict(fallback_preset)
        matn_hex = fixed_matn

    ranglar = {
        "asosiy": normalize_hex(cand_colors["asosiy"], base_colors["asosiy"]),
        "ikkilamchi": normalize_hex(cand_colors["ikkilamchi"], base_colors["ikkilamchi"]),
        "fon": fon_hex,
        "matn": matn_hex,
        "urgu": normalize_hex(cand_colors["urgu"], base_colors["urgu"]),
    }

    cand_fonts = candidate.get("shriftlar") if isinstance(candidate.get("shriftlar"), dict) else {}
    sarlavha_font = str(cand_fonts.get("sarlavha") or "").strip()
    matn_font = str(cand_fonts.get("matn") or "").strip()
    if sarlavha_font not in ALLOWED_FONTS or matn_font not in ALLOWED_FONTS:
        return dict(fallback_preset)

    base_sizes = fallback_preset["olchamlar"]
    cand_sizes = candidate.get("olchamlar") if isinstance(candidate.get("olchamlar"), dict) else {}
    try:
        s_pt = int(cand_sizes.get("sarlavha_pt", base_sizes["sarlavha_pt"]))
        m_pt = int(cand_sizes.get("matn_pt", base_sizes["matn_pt"]))
        i_pt = int(cand_sizes.get("izoh_pt", base_sizes["izoh_pt"]))
    except (TypeError, ValueError):
        return dict(fallback_preset)

    if not (36 <= s_pt <= 44):
        s_pt = int(base_sizes["sarlavha_pt"])
    if not (18 <= m_pt <= 24):
        m_pt = int(base_sizes["matn_pt"])
    if not (12 <= i_pt <= 14):
        i_pt = int(base_sizes["izoh_pt"])

    cand_layout = candidate.get("layout") if isinstance(candidate.get("layout"), dict) else {}
    base_layout = dict(fallback_preset["layout"])
    merged_layout = {
        "muqova": str(cand_layout.get("muqova") or base_layout["muqova"]).strip(),
        "kontent": str(cand_layout.get("kontent") or base_layout["kontent"]).strip(),
        "statistika": str(cand_layout.get("statistika") or base_layout["statistika"]).strip(),
        "xulosa": str(cand_layout.get("xulosa") or base_layout["xulosa"]).strip(),
    }

    return {
        "nomi": str(candidate.get("nomi") or fallback_preset["nomi"]).strip() or fallback_preset["nomi"],
        "uslub": str(candidate.get("uslub") or fallback_preset["uslub"]).strip() or fallback_preset["uslub"],
        "ranglar": ranglar,
        "shriftlar": {"sarlavha": sarlavha_font, "matn": matn_font},
        "olchamlar": {"sarlavha_pt": s_pt, "matn_pt": m_pt, "izoh_pt": i_pt},
        "ikonka_uslubi": str(candidate.get("ikonka_uslubi") or fallback_preset["ikonka_uslubi"]).strip(),
        "grafik_uslubi": str(candidate.get("grafik_uslubi") or fallback_preset["grafik_uslubi"]).strip(),
        "rasm_uslubi": str(candidate.get("rasm_uslubi") or fallback_preset["rasm_uslubi"]).strip(),
        "layout": merged_layout,
    }


async def generate_custom_design(
    mavzu: str,
    mavzu_turi: str,
    istak: str = "",
    daraja: str = "bakalavr",
) -> dict[str, Any]:
    """
    Faqat 'Maxsus dizayn' tanlanganda Gemini orqali dizayn tizimi yaratadi.
    Xato yoki yaroqsiz javob bo'lsa mos preset temaga qaytadi.
    """
    fallback = select_theme(mavzu_turi)
    api_key = _get_api_key()
    if not api_key:
        logger.warning("GEMINI_API_KEY topilmadi, '%s' preset dizayni ishlatildi.", fallback["nomi"])
        return fallback

    normalized_level = _normalize_daraja(daraja)
    system_prompt = f"{BASE_RULES.replace('{daraja}', normalized_level)}\n\n{DESIGN_SYSTEM_EXTRA}"
    user_prompt = (
        DESIGN_USER_TEMPLATE.replace("{mavzu}", (mavzu or "").strip())
        .replace("{mavzu_turi}", (mavzu_turi or "ilmiy").strip())
        .replace("{istak}", (istak or "aniq va o'qishga qulay").strip())
    )

    model_name = _get_gemini_model_name()
    timeout_sec = float(os.environ.get("AI_TIMEOUT_SECONDS") or "60")

    try:
        try:
            raw_text = await asyncio.wait_for(
                asyncio.to_thread(_call_genai_design_sync, system_prompt, user_prompt, model_name, api_key),
                timeout=timeout_sec,
            )
        except ModuleNotFoundError:
            raw_text = await asyncio.wait_for(
                asyncio.to_thread(_call_legacy_design_sync, system_prompt, user_prompt, model_name, api_key),
                timeout=timeout_sec,
            )
        parsed = json.loads(_extract_json_text(raw_text))
        return _validate_and_merge_design(parsed, fallback)
    except Exception as exc:
        logger.warning("Maxsus dizayn validatsiyadan o'tmadi (%s), presetga qaytilmoqda.", exc)
        return fallback


async def resolve_presentation_design(
    mavzu_turi: str,
    design_mode: str = "avto",
    mavzu: str = "",
    istak: str = "",
    daraja: str = "bakalavr",
) -> dict[str, Any]:
    """
    Oddiy/avto holatda Gemini chaqirmasdan `select_theme(mavzu_turi)` qaytaradi.
    Faqat `design_mode` 'maxsus' yoki 'maxsus dizayn' bo'lsa `generate_custom_design` chaqiradi.
    """
    mode_norm = (design_mode or "avto").strip().lower()
    if mode_norm in ("maxsus", "maxsus dizayn", "custom"):
        return await generate_custom_design(
            mavzu=mavzu,
            mavzu_turi=mavzu_turi,
            istak=istak,
            daraja=daraja,
        )
    return select_theme(mavzu_turi)

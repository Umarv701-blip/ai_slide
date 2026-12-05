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
from ai.prompts.infographic import INFOGRAPHIC_SYSTEM_EXTRA, INFOGRAPHIC_USER_TEMPLATE
from presentation.themes import select_theme

load_dotenv()

logger = logging.getLogger("ai_slide_bot.infographic_generator")

BLOCK_ORDER: tuple[tuple[str, str, str], ...] = (
    ("muammo", "Muammo", "⚠️"),
    ("sabab", "Sabab", "🔎"),
    ("statistika", "Fakt va statistika", "📊"),
    ("yechim", "Yechim", "💡"),
    ("natija", "Natija", "✅"),
    ("ozbekiston", "O'zbekiston", "🇺🇿"),
    ("kelajak", "Kelajak", "🚀"),
)

ALLOWED_CHART_TYPES: tuple[str, ...] = (
    "karta",
    "ustunli",
    "doira",
    "chiziqli",
    "taqqoslash",
    "timeline",
    "yoq",
)


class InfographicGenerationError(Exception):
    """Infografika ma'lumotlarini yaratishda xatolik."""


def _limit_words(text: str, max_words: int) -> str:
    words = " ".join((text or "").strip().split()).split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]).rstrip(",;:-")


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


async def _request_infographic_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise InfographicGenerationError("GEMINI_API_KEY topilmadi.")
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


def _parse_numeric_value(raw_val: Any) -> float | None:
    if isinstance(raw_val, (int, float)) and not isinstance(raw_val, bool):
        return float(raw_val)
    if isinstance(raw_val, str):
        m = re.search(r"-?\d+(?:[.,]\d+)?", raw_val.strip())
        if m:
            try:
                return float(m.group(0).replace(",", "."))
            except ValueError:
                return None
    return None


def _normalize_chart_data(raw_chart_data: Any, chart_type: str) -> tuple[str, list[dict[str, Any]]]:
    if not isinstance(raw_chart_data, list):
        return ("karta" if chart_type == "karta" else "yoq"), []

    cleaned_points: list[dict[str, Any]] = []
    for item in raw_chart_data:
        if not isinstance(item, dict):
            continue
        nomi = str(item.get("nomi") or item.get("label") or item.get("korsatkich") or "").strip()
        num = _parse_numeric_value(item.get("qiymat") if "qiymat" in item else item.get("value"))
        if nomi and num is not None:
            cleaned_points.append({"nomi": nomi[:30], "qiymat": num})

    if not cleaned_points:
        return ("karta" if chart_type == "karta" else "yoq"), []

    final_type = chart_type if chart_type in ALLOWED_CHART_TYPES and chart_type != "yoq" else "ustunli"
    return final_type, cleaned_points[:6]


def _normalize_block(
    raw_block: dict[str, Any],
    expected_type: str,
    default_title: str,
    default_emoji: str,
    concept_chain: dict[str, Any],
) -> dict[str, Any]:
    title = _limit_words(str(raw_block.get("sarlavha") or default_title).strip(), 3) or default_title

    raw_facts = raw_block.get("faktlar")
    facts: list[str] = []
    if isinstance(raw_facts, list):
        for f in raw_facts[:2]:
            f_clean = _limit_words(str(f or "").strip(), 10)
            if f_clean:
                facts.append(f_clean)

    if not facts:
        chain_node = concept_chain.get(expected_type) if isinstance(concept_chain.get(expected_type), dict) else {}
        fallback_txt = str(chain_node.get("mazmun") or chain_node.get("sarlavha") or default_title)
        facts = [_limit_words(fallback_txt, 10)]

    emoji = str(raw_block.get("ikonka_emoji") or default_emoji).strip() or default_emoji
    icon_idea = str(raw_block.get("ikonka_goyasi") or f"{title} uchun belgi").strip()

    raw_chart_type = str(raw_block.get("grafik_turi") or "yoq").strip().lower()
    chart_type, chart_data = _normalize_chart_data(raw_block.get("grafik_malumot"), raw_chart_type)

    short_text = _limit_words(
        str(raw_block.get("qisqa_matn") or facts[0]).strip(),
        25,
    )

    return {
        "tur": expected_type,
        "sarlavha": title,
        "faktlar": facts,
        "ikonka_goyasi": icon_idea,
        "ikonka_emoji": emoji,
        "grafik_turi": chart_type,
        "grafik_malumot": chart_data,
        "qisqa_matn": short_text,
    }


async def generate_infographic_content(
    mavzu: str,
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    theme: dict[str, Any] | None = None,
    daraja: str = "bakalavr",
) -> dict[str, Any]:
    """7 blokli infografika kontentini yaratadi."""
    cleaned_topic = " ".join((mavzu or "").strip().split())
    if len(cleaned_topic) < 2:
        raise ValueError("Mavzu matni juda qisqa yoki bo'sh.")

    level = _normalize_daraja(daraja)
    analysis_data = tahlil_json if isinstance(tahlil_json, dict) else {}
    concept_data = konsepsiya_json if isinstance(konsepsiya_json, dict) else {}
    active_theme = theme if isinstance(theme, dict) and isinstance(theme.get("ranglar"), dict) else select_theme(
        str(analysis_data.get("mavzu_turi") or "ilmiy")
    )

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{INFOGRAPHIC_SYSTEM_EXTRA}"
    user_prompt = (
        INFOGRAPHIC_USER_TEMPLATE.replace("{mavzu}", cleaned_topic)
        .replace("{tahlil_json}", json.dumps(analysis_data, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(concept_data, ensure_ascii=False, indent=2))
    )

    raw_data: dict[str, Any] = {}
    for attempt in range(2):
        try:
            prompt_to_send = user_prompt if attempt == 0 else f"{user_prompt}\n\nAynan 7 ta blokdan iborat to'g'ri JSON qaytaring."
            raw_data = await _request_infographic_json(system_prompt, prompt_to_send)
            break
        except Exception as exc:
            if attempt == 1:
                logger.warning("Infografika JSON xatosi (%s), zanjir asosida bloklar tuziladi.", exc)

    raw_blocks = raw_data.get("bloklar") if isinstance(raw_data.get("bloklar"), list) else []
    chain = concept_data.get("zanjir") if isinstance(concept_data.get("zanjir"), dict) else {}

    def _match_block(b_type: str, idx: int) -> dict[str, Any]:
        for rb in raw_blocks:
            if isinstance(rb, dict):
                t_val = str(rb.get("tur") or "").strip().lower()
                if t_val == b_type:
                    return rb
                if b_type == "statistika" and t_val in ("fakt", "fakt/statistika", "statistika"):
                    return rb
                if b_type == "ozbekiston" and t_val in ("ozbekiston", "o'zbekiston", "uzbekistan"):
                    return rb
        if idx < len(raw_blocks) and isinstance(raw_blocks[idx], dict):
            return raw_blocks[idx]
        return {}

    blocks_out: list[dict[str, Any]] = []
    for idx, (b_type, b_title, b_emoji) in enumerate(BLOCK_ORDER):
        src = _match_block(b_type, idx)
        blocks_out.append(_normalize_block(src, b_type, b_title, b_emoji, chain))

    main_title = _limit_words(str(raw_data.get("sarlavha") or cleaned_topic).strip(), 8) or cleaned_topic

    return {
        "sarlavha": main_title,
        "mavzu": cleaned_topic,
        "bloklar": blocks_out,
        "theme": active_theme,
    }

# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\essay_generator.py
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from dotenv import load_dotenv

from ai.analyzer import _get_api_key, _get_gemini_model_name, _normalize_daraja
from ai.prompts.base import BASE_RULES
from ai.prompts.essay import ESSAY_SYSTEM_EXTRA, ESSAY_USER_TEMPLATE

load_dotenv()

logger = logging.getLogger("ai_slide_bot.essay_generator")

ESSAY_PARTS_ORDER: tuple[tuple[str, str], ...] = (
    ("kirish", "Kirish"),
    ("shaxsiy_fikr", "Shaxsiy fikr"),
    ("hayotiy_misol", "Hayotiy misol"),
    ("muammo", "Muammo"),
    ("tahlil", "Tahlil"),
    ("yechim", "Yechim"),
    ("kelajak_qarashi", "Kelajak qarashi"),
    ("xulosa", "Xulosa"),
)


class EssayGenerationError(Exception):
    """Insho yaratishda yuzaga keladigan xatolik."""


def _parse_target_words(hajm: str) -> int:
    raw = (hajm or "").strip().lower()
    match = re.search(r"(\d{2,4})", raw)
    if match:
        val = int(match.group(1))
        if val >= 100:
            return val
    if "qisqa" in raw:
        return 300
    if "uzun" in raw:
        return 800
    return 500


def _normalize_tone(ohang: str) -> str:
    raw = (ohang or "").strip().lower()
    if "rasm" in raw:
        return "rasmiy"
    if "samim" in raw:
        return "samimiy"
    if "publits" in raw:
        return "publitsistik"
    return "publitsistik"


def _word_count(text: str) -> int:
    return len((text or "").strip().split())


def _is_within_tolerance(words: int, target: int, tolerance: float = 0.15) -> bool:
    low = int(target * (1.0 - tolerance))
    high = int(target * (1.0 + tolerance))
    return low <= words <= high


def _strip_section_labels(text: str) -> str:
    cleaned = text or ""
    forbidden_labels = [
        "Kirish:",
        "Shaxsiy fikr:",
        "Hayotiy misol:",
        "Muammo:",
        "Tahlil:",
        "Yechim:",
        "Kelajak qarashi:",
        "Xulosa:",
    ]
    for lbl in forbidden_labels:
        cleaned = re.sub(rf"(?im)^\s*{re.escape(lbl)}\s*", "", cleaned)
    return cleaned.strip()


def _extract_json_text(raw_text: str) -> str:
    cleaned = (raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1].strip()
    return cleaned.strip()


def _call_genai_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str, temp: float = 0.55) -> str:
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


def _call_legacy_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str, temp: float = 0.55) -> str:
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


async def _request_essay_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise EssayGenerationError("GEMINI_API_KEY topilmadi.")
    model_name = _get_gemini_model_name()
    timeout_sec = float(os.environ.get("AI_TIMEOUT_SECONDS") or "90")

    try:
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_call_genai_sync, system_prompt, user_prompt, model_name, api_key, 0.55),
            timeout=timeout_sec,
        )
    except ModuleNotFoundError:
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_call_legacy_sync, system_prompt, user_prompt, model_name, api_key, 0.55),
            timeout=timeout_sec,
        )

    parsed = json.loads(_extract_json_text(raw_text))
    if not isinstance(parsed, dict):
        raise json.JSONDecodeError("Javob JSON obyekt emas.", raw_text, 0)
    return parsed


def _assemble_full_text(data: dict[str, Any], mavzu: str) -> str:
    direct_full = _strip_section_labels(str(data.get("toliq_matn") or "").strip())
    if direct_full:
        return direct_full

    parts: list[str] = []
    for key, _ in ESSAY_PARTS_ORDER:
        val = str(data.get(key) or "").strip()
        if val:
            parts.append(val)
    if parts:
        return "\n\n".join(parts)
    return f"«{mavzu}» mavzusi yuzasidan mulohazalar."


async def generate_essay(
    mavzu: str,
    daraja: str = "bakalavr",
    hajm: str = "orta ~500",
    ohang: str = "publitsistik",
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Berilgan tahlil va konsepsiya asosida insho yaratadi.
    Hajm maqsad so'z soniga (+-15%) mos kelishini tekshiradi.
    """
    cleaned_topic = " ".join((mavzu or "").strip().split())
    if len(cleaned_topic) < 2:
        raise ValueError("Mavzu matni juda qisqa yoki bo'sh.")

    level = _normalize_daraja(daraja)
    tone = _normalize_tone(ohang)
    target_words = _parse_target_words(hajm)
    min_words = int(target_words * 0.85)
    max_words = int(target_words * 1.15)

    analysis_data = tahlil_json if isinstance(tahlil_json, dict) else {}
    concept_data = konsepsiya_json if isinstance(konsepsiya_json, dict) else {}

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{ESSAY_SYSTEM_EXTRA}"
    base_user_prompt = (
        ESSAY_USER_TEMPLATE.replace("{mavzu}", cleaned_topic)
        .replace("{daraja}", level)
        .replace("{hajm}", f"{hajm} (maqsad: ~{target_words} so'z, {min_words}-{max_words} so'z oralig'ida)")
        .replace("{ohang}", tone)
        .replace("{tahlil_json}", json.dumps(analysis_data, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(concept_data, ensure_ascii=False, indent=2))
    )

    data: dict[str, Any] = {}
    full_text = ""

    best_data: dict | None = None
    best_text: str = ""
    last_exc: Exception | None = None

    for attempt in range(2):
        hint = ""
        if attempt > 0 and best_text:
            current_wc = _word_count(best_text)
            hint = (
                f"\n\nMUHIM: 'toliq_matn' hajmi {min_words} dan {max_words} so'zgacha bo'lishi shart "
                f"(oldingi urinishda {current_wc} so'z chiqdi). Bo'lim nomlarini matnga yozmang."
            )
        try:
            candidate_data = await asyncio.wait_for(
                _request_essay_json(system_prompt, base_user_prompt + hint),
                timeout=75.0,
            )
            candidate_text = _assemble_full_text(candidate_data, cleaned_topic)
            if _word_count(candidate_text) > _word_count(best_text):
                best_data = candidate_data
                best_text = candidate_text
            if _is_within_tolerance(_word_count(best_text), target_words, tolerance=0.35):
                break
        except Exception as exc:
            last_exc = exc
            if best_data and _word_count(best_text) >= max(120, min_words // 2):
                break
            if attempt == 1:
                detail = str(exc).strip() or type(exc).__name__
                raise EssayGenerationError(f"Insho yaratishda xatolik ({detail})") from exc

    if best_data is None:
        detail = (str(last_exc).strip() or type(last_exc).__name__) if last_exc else "Noma'lum xato"
        raise EssayGenerationError(f"Insho yaratishda xatolik ({detail})")

    data = best_data
    full_text = best_text

    title = str(data.get("sarlavha") or cleaned_topic).strip() or cleaned_topic
    parts_dict = {key: str(data.get(key) or "").strip() for key, _ in ESSAY_PARTS_ORDER}

    return {
        "sarlavha": title,
        "mavzu": cleaned_topic,
        "daraja": level,
        "hajm": hajm,
        "ohang": tone,
        "maqsad_soz": target_words,
        "soz_soni": _word_count(full_text),
        "toliq_matn": full_text,
        "qismlar": parts_dict,
    }


def split_telegram_message(text: str, limit: int = 4096) -> list[str]:
    """Matnni Telegram 4096 belgilik chegarasidan oshmaydigan qismlarga bo'ladi."""
    content = (text or "").strip()
    if not content:
        return [""]
    if len(content) <= limit:
        return [content]

    chunks: list[str] = []
    remaining = content
    while remaining:
        if len(remaining) <= limit:
            chunks.append(remaining.strip())
            break
        split_pos = remaining.rfind("\n\n", 0, limit)
        if split_pos == -1:
            split_pos = remaining.rfind("\n", 0, limit)
        if split_pos == -1:
            split_pos = remaining.rfind(" ", 0, limit)
        if split_pos <= 0:
            split_pos = limit
        part = remaining[:split_pos].strip()
        if part:
            chunks.append(part)
        remaining = remaining[split_pos:].strip()

    return chunks or [content[:limit]]


def format_essay_main_message(essay: dict[str, Any]) -> str:
    """Foydalanuvchiga faqat sarlavha va toliq_matn ni qaytaradi."""
    title = str(essay.get("sarlavha") or "Insho").strip()
    body = str(essay.get("toliq_matn") or "").strip()
    return f"<b>{title}</b>\n\n{body}".strip()


def format_essay_structure_message(essay: dict[str, Any]) -> str:
    """'Tuzilmani ko'rish' tugmasi ostida ko'rinadigan qismlarni shakllantiradi."""
    title = str(essay.get("sarlavha") or "Insho").strip()
    parts = essay.get("qismlar") if isinstance(essay.get("qismlar"), dict) else {}
    lines: list[str] = [f"🧩 <b>Insho tuzilmasi: {title}</b>", ""]
    for key, label in ESSAY_PARTS_ORDER:
        val = str(parts.get(key) or "").strip()
        if val:
            lines.append(f"<b>{label}:</b>\n{val}\n")
    return "\n".join(lines).strip()


def build_essay_structure_keyboard(session_id: str = "default") -> InlineKeyboardMarkup:
    """Insho ostida 'Tuzilmani ko'rish' tugmasini qaytaradi."""
    safe_sid = re.sub(r"[^A-Za-z0-9_-]", "", str(session_id or "default"))[:32] or "default"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Tuzilmani ko'rish", callback_data=f"essay_struct:{safe_sid}")]
        ]
    )


def build_essay_docx(essay: dict[str, Any], output_path: str | Path = "insho.docx") -> str:
    """Inshoni .docx formatda faylga saqlaydi."""
    doc = Document()
    for section in doc.sections:
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)

    title = str(essay.get("sarlavha") or "Insho").strip()
    body = str(essay.get("toliq_matn") or "").strip()

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(12)
    r_title = p_title.add_run(title)
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(16)
    r_title.bold = True

    for para_text in body.split("\n\n"):
        cleaned = para_text.strip()
        if not cleaned:
            continue
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.first_line_indent = Cm(1.25)
        p.paragraph_format.space_after = Pt(6)
        r = p.add_run(cleaned)
        r.font.name = "Times New Roman"
        r.font.size = Pt(14)

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return str(out_file)

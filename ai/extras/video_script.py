from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from dotenv import load_dotenv

from ai.analyzer import _get_api_key, _get_gemini_model_name, _normalize_daraja
from ai.prompts.base import BASE_RULES

load_dotenv()

logger = logging.getLogger("ai_slide_bot.extras.video_script")

DURATION_WORD_RANGES: dict[int, tuple[int, int]] = {
    60: (110, 130),
    75: (140, 165),
    90: (170, 200),
}

VIDEO_SCRIPT_SYSTEM_EXTRA: str = (
    "Siz qisqa video ssenariy muallifisiz. Voice-over og'zaki nutq uslubida, "
    "tushunarli va jonli bo'lsin."
)

VIDEO_SCRIPT_USER_TEMPLATE: str = """MAVZU: {mavzu}  DAVOMIYLIK: {davomiylik} soniya
TAHLIL: {tahlil_json}  KONSEPSIYA: {konsepsiya_json}
JSON qaytaring:
{"davomiylik_soniya": {davomiylik}, "umumiy_voiceover_soz_soni": 0,
 "qatorlar": [{"vaqt": "0-5 s", "bosqich": "hook | muammo | fakt | yechim | natija | yakun", "kadr": "ekranda nima ko'rinadi", "ekran_matni": "qisqa, 6 so'zgacha", "voice_over": "diktor matni"}]}
Tuzilma: Hook (dastlabki 3-5 soniyada e'tiborni tortuvchi savol yoki fakt) -> Muammo -> Fakt (faqat tahlildagi raqam, yili bilan) -> Yechim -> Natija -> Kuchli yakun (harakatga chaqiruv). Voice-over umumiy hajmi: 60 s uchun 110-130 so'z, 75 s uchun 140-165, 90 s uchun 170-200 so'z. Vaqt oraliqlari uzluksiz bo'lib, davomiylikka teng bo'lsin."""


class VideoScriptError(Exception):
    """Video skript yaratishda yuzaga keladigan xatolik."""


def normalize_duration_seconds(davomiylik: int | str) -> int:
    try:
        val = int(str(davomiylik).strip().replace("s", "").replace("soniya", ""))
    except Exception:
        return 60
    if val in DURATION_WORD_RANGES:
        return val
    return min(DURATION_WORD_RANGES.keys(), key=lambda d: abs(d - val))


def count_words(text: str) -> int:
    tokens = re.findall(r"\b\w+(?:['’`-]\w+)*\b", text or "", flags=re.UNICODE)
    return len(tokens) if tokens else len((text or "").split())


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
            temperature=0.55,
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
            "temperature": 0.55,
        },
    )
    response = model.generate_content(user_prompt)
    return getattr(response, "text", None) or ""


async def _request_script_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise VideoScriptError("GEMINI_API_KEY topilmadi.")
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


def _limit_screen_text(text: str, max_words: int = 6) -> str:
    words = " ".join((text or "").strip().split()).split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]).rstrip(",;:-")


def _normalize_rows(raw_rows: Any, duration_sec: int) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    if isinstance(raw_rows, list):
        for r in raw_rows:
            if not isinstance(r, dict):
                continue
            vaqt = " ".join(str(r.get("vaqt") or "").strip().split())
            bosqich = str(r.get("bosqich") or "bosqich").strip().lower()
            kadr = " ".join(str(r.get("kadr") or "").strip().split())
            ekran = _limit_screen_text(str(r.get("ekran_matni") or ""), max_words=6)
            vo = " ".join(str(r.get("voice_over") or "").strip().split())
            if vo:
                rows.append(
                    {
                        "vaqt": vaqt or f"0-{duration_sec} s",
                        "bosqich": bosqich,
                        "kadr": kadr or "Mavzuga mos vizual kadr",
                        "ekran_matni": ekran or "Asosiy tezis",
                        "voice_over": vo,
                    }
                )
    return rows


def total_voiceover_words(rows: list[dict[str, str]]) -> int:
    return sum(count_words(r.get("voice_over", "")) for r in rows)


async def generate_video_script(
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    davomiylik: int | str = 60,
    mavzu: str = "",
    daraja: str = "bakalavr",
    max_retries: int = 2,
) -> dict[str, Any]:
    """60, 75 yoki 90 soniyalik video ssenariy yaratadi va voice_over so'z sonini tekshiradi."""
    duration = normalize_duration_seconds(davomiylik)
    min_w, max_w = DURATION_WORD_RANGES[duration]
    level = _normalize_daraja(daraja)

    analysis = tahlil_json if isinstance(tahlil_json, dict) else {}
    concept = konsepsiya_json if isinstance(konsepsiya_json, dict) else {}
    topic = " ".join(
        (
            mavzu
            or analysis.get("mavzu")
            or concept.get("mavzu")
            or "Tanlangan mavzu"
        )
        .strip()
        .split()
    )

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{VIDEO_SCRIPT_SYSTEM_EXTRA}"
    base_user_prompt = (
        VIDEO_SCRIPT_USER_TEMPLATE.replace("{mavzu}", topic)
        .replace("{davomiylik}", str(duration))
        .replace("{tahlil_json}", json.dumps(analysis, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(concept, ensure_ascii=False, indent=2))
    )

    rows: list[dict[str, str]] = []
    word_cnt = 0
    prompt_cur = base_user_prompt

    for attempt in range(max_retries + 1):
        parsed = await _request_script_json(system_prompt, prompt_cur)
        cand_rows = _normalize_rows(parsed.get("qatorlar"), duration)
        cand_words = total_voiceover_words(cand_rows)
        rows = cand_rows
        word_cnt = cand_words

        if min_w <= cand_words <= max_w:
            break

        if attempt < max_retries:
            if cand_words < min_w:
                guidance = (
                    f"Hozirgi voice_over so'z soni {cand_words} ta, lekin {duration} soniya uchun "
                    f"kamida {min_w} ta va ko'pi bilan {max_w} ta so'z bo'lishi SHART. "
                    f"Voice-over matnlarini batafsilroq va jonliroq qilib kengaytiring."
                )
            else:
                guidance = (
                    f"Hozirgi voice_over so'z soni {cand_words} ta, lekin {duration} soniya uchun "
                    f"kamida {min_w} ta va ko'pi bilan {max_w} ta so'z bo'lishi SHART. "
                    f"Voice-over matnlarini ixchamlashtirib, aynan {min_w}-{max_w} so'z oralig'iga keltiring."
                )
            prompt_cur = f"{base_user_prompt}\n\nDIQQAT ({attempt + 1}-qayta urinish): {guidance}"

    return {
        "mavzu": topic,
        "davomiylik_soniya": duration,
        "kutilgan_soz_oraligi": [min_w, max_w],
        "umumiy_voiceover_soz_soni": word_cnt,
        "qatorlar": rows,
    }


def format_video_script_lines(script_data: dict[str, Any]) -> list[str]:
    """Telegram'da qator-qator yuborish uchun matn bloklarini qaytaradi."""
    topic = str(script_data.get("mavzu") or "Video skript").strip()
    dur = script_data.get("davomiylik_soniya", 60)
    w_count = script_data.get("umumiy_voiceover_soz_soni", 0)
    rows = script_data.get("qatorlar") if isinstance(script_data.get("qatorlar"), list) else []

    header = f"🎬 <b>Video skript:</b> {topic} ({dur} s | Voice-over: {w_count} so'z)"
    lines: list[str] = [header]
    for r in rows:
        if not isinstance(r, dict):
            continue
        vaqt = str(r.get("vaqt") or "").strip()
        kadr = str(r.get("kadr") or "").strip()
        ekran = str(r.get("ekran_matni") or "").strip()
        vo = str(r.get("voice_over") or "").strip()
        lines.append(f"⏱ {vaqt} | 🎬 {kadr} | 📝 {ekran} | 🎙 {vo}")
    return lines


def build_video_script_docx(
    script_data: dict[str, Any],
    output_path: str | Path = "video_skript.docx",
) -> str:
    """Video skriptni .docx jadval ko'rinishida saqlaydi."""
    doc = Document()
    for section in doc.sections:
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)

    topic = str(script_data.get("mavzu") or "Video skript").strip()
    dur = script_data.get("davomiylik_soniya", 60)
    w_count = script_data.get("umumiy_voiceover_soz_soni", 0)
    rows = script_data.get("qatorlar") if isinstance(script_data.get("qatorlar"), list) else []

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(f"VIDEO SKRIPT — {topic}")
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(15)
    r_title.bold = True

    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_meta = p_meta.add_run(f"Davomiylik: {dur} soniya | Umumiy voice-over: {w_count} so'z")
    r_meta.font.name = "Times New Roman"
    r_meta.font.size = Pt(11)

    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    headers = ("Vaqt", "Kadr", "Ekrandagi matn", "Voice-over")
    hdr_cells = table.rows[0].cells
    for i, h_text in enumerate(headers):
        hdr_cells[i].text = h_text

    for r in rows:
        if not isinstance(r, dict):
            continue
        row_cells = table.add_row().cells
        row_cells[0].text = str(r.get("vaqt") or "")
        row_cells[1].text = str(r.get("kadr") or "")
        row_cells[2].text = str(r.get("ekran_matni") or "")
        row_cells[3].text = str(r.get("voice_over") or "")

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return str(out_file)

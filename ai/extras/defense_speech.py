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

logger = logging.getLogger("ai_slide_bot.extras.defense_speech")

DEFENSE_SPEECH_WORD_RANGE: tuple[int, int] = (360, 420)

SPEECH_PARTS_ORDER: tuple[tuple[str, str], ...] = (
    ("salomlashish", "Salomlashish va tanishtiruv"),
    ("mavzu", "Mavzu"),
    ("dolzarblik", "Dolzarblik"),
    ("muammo", "Muammo"),
    ("tahlil", "Tahlil"),
    ("yechim", "Yechim"),
    ("natija", "Natija"),
    ("xulosa", "Xulosa"),
    ("rahmat", "Rahmat / Yakun"),
)

DEFENSE_SPEECH_SYSTEM_EXTRA: str = (
    "Siz notiqlik murabbiysiz. Nutq jonli, ishonchli va tabiiy bo'lsin; "
    "kitobiy gaplardan qoching. Slayd matnini takrorlamang."
)

DEFENSE_SPEECH_USER_TEMPLATE: str = """MAVZU: {mavzu}  MUALLIF: {muallif}  MUASSASA: {muassasa}
SLAYDLAR: {slaydlar_json}  TAHLIL: {tahlil_json}  KONSEPSIYA: {konsepsiya_json}
3 daqiqalik (taxminan 360-420 so'z) himoya nutqini JSON qiling:
{"nutq": [{"qism": "salomlashish | mavzu | dolzarblik | muammo | tahlil | yechim | natija | xulosa | rahmat", "matn": "", "slayd_ishora": "qaysi slayd nomeri/sarlavhasida ko'rsatiladi yoki ''", "taxminiy_soniya": 0}],
 "soz_soni": 0, "ogohlantirish": "nutqda e'tibor beriladigan 2-3 maslahat (pauza, urg'u)"}
Salomlashishda komissiyaga hurmat bilan murojaat qiling va o'zingizni tanishtiring (muallif va muassasa). Nutq o'rtasida bir marta retorik savol bering. Raqamlar faqat tahlildan. Oxirida minnatdorchilik bilan yakunlang."""


class DefenseSpeechError(Exception):
    """Himoya nutqi yaratishda yuzaga keladigan xatolik."""


def count_speech_words(text: str) -> int:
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
            temperature=0.6,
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
            "temperature": 0.6,
        },
    )
    response = model.generate_content(user_prompt)
    return getattr(response, "text", None) or ""


async def _request_speech_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise DefenseSpeechError("GEMINI_API_KEY topilmadi.")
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


def _summarize_slides_for_prompt(slaydlar_json: Any) -> dict[str, Any]:
    if not slaydlar_json:
        return {"slaydlar_soni": 0, "slaydlar": []}

    items: list[dict[str, Any]] = []
    if isinstance(slaydlar_json, dict):
        raw_list = slaydlar_json.get("slaydlar") or slaydlar_json.get("slides") or []
    elif isinstance(slaydlar_json, list):
        raw_list = slaydlar_json
    else:
        raw_list = []

    for idx, sl in enumerate(raw_list, start=1):
        if isinstance(sl, dict):
            num = sl.get("slayd_raqami") or sl.get("raqam") or sl.get("index") or idx
            title = str(sl.get("sarlavha") or sl.get("title") or f"{idx}-slayd").strip()
            items.append({"slayd": num, "sarlavha": title})
        elif isinstance(sl, str) and sl.strip():
            items.append({"slayd": idx, "sarlavha": sl.strip()})

    return {
        "slaydlar_soni": len(items),
        "slaydlar": items,
    }


def _normalize_speech_parts(raw_parts: Any) -> list[dict[str, Any]]:
    parts_list = raw_parts if isinstance(raw_parts, list) else []
    normalized: list[dict[str, Any]] = []

    for idx, (p_key, p_label) in enumerate(SPEECH_PARTS_ORDER):
        matched: dict[str, Any] | None = None
        for rp in parts_list:
            if isinstance(rp, dict):
                q_val = str(rp.get("qism") or "").strip().lower()
                if q_val == p_key or (p_key == "rahmat" and q_val in ("yakun", "minnatdorchilik", "rahmat")):
                    matched = rp
                    break
        if matched is None and idx < len(parts_list) and isinstance(parts_list[idx], dict):
            matched = parts_list[idx]

        matn = " ".join(str((matched or {}).get("matn") or "").strip().split())
        ishora = " ".join(str((matched or {}).get("slayd_ishora") or "").strip().split())
        try:
            sec_val = int((matched or {}).get("taxminiy_soniya") or 20)
        except Exception:
            sec_val = 20

        normalized.append(
            {
                "qism": p_key,
                "nomi": p_label,
                "matn": matn,
                "slayd_ishora": ishora,
                "taxminiy_soniya": max(5, sec_val),
            }
        )

    return normalized


def total_speech_words(parts: list[dict[str, Any]]) -> int:
    return sum(count_speech_words(p.get("matn", "")) for p in parts)


async def generate_defense_speech(
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    muallif: str = "Muallif",
    muassasa: str = "Oliy ta'lim muassasasi",
    slaydlar_json: Any = None,
    davomiylik_daqiqa: float = 3.0,
    mavzu: str = "",
    daraja: str = "bakalavr",
    max_retries: int = 2,
) -> dict[str, Any]:
    """
    3 daqiqalik (360-420 so'z) himoya nutqini yaratadi va so'z sonini 360-420
    diapazonida tekshiradi (chiqsa qayta so'raydi).
    """
    min_w, max_w = DEFENSE_SPEECH_WORD_RANGE
    level = _normalize_daraja(daraja)
    analysis = tahlil_json if isinstance(tahlil_json, dict) else {}
    concept = konsepsiya_json if isinstance(konsepsiya_json, dict) else {}
    slides_summary = _summarize_slides_for_prompt(slaydlar_json)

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
    author = " ".join((muallif or "Muallif").strip().split())
    institution = " ".join((muassasa or "Muassasa").strip().split())

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{DEFENSE_SPEECH_SYSTEM_EXTRA}"
    base_user_prompt = (
        DEFENSE_SPEECH_USER_TEMPLATE.replace("{mavzu}", topic)
        .replace("{muallif}", author)
        .replace("{muassasa}", institution)
        .replace("{slaydlar_json}", json.dumps(slides_summary, ensure_ascii=False))
        .replace("{tahlil_json}", json.dumps(analysis, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(concept, ensure_ascii=False, indent=2))
    )

    parts_out: list[dict[str, Any]] = []
    word_count = 0
    advice = "Gaplar orasida [pauza] qiling, asosiy raqam va xulosalarda ovoz urg'usini kuchaytiring."
    prompt_cur = base_user_prompt

    for attempt in range(max_retries + 1):
        parsed = await _request_speech_json(system_prompt, prompt_cur)
        cand_parts = _normalize_speech_parts(parsed.get("nutq"))
        cand_words = total_speech_words(cand_parts)
        parts_out = cand_parts
        word_count = cand_words

        raw_advice = " ".join(str(parsed.get("ogohlantirish") or "").strip().split())
        if raw_advice:
            advice = raw_advice

        if min_w <= cand_words <= max_w:
            break

        if attempt < max_retries:
            if cand_words < min_w:
                hint = (
                    f"Hozirgi nutq so'z soni {cand_words} ta, lekin 3 daqiqalik himoya nutqi "
                    f"aynan {min_w}-{max_w} so'z oralig'ida bo'lishi SHART. "
                    f"Qismlardagi jonli izohlarni kengaytirib, jami {min_w}-{max_w} so'zga yetkazing."
                )
            else:
                hint = (
                    f"Hozirgi nutq so'z soni {cand_words} ta, lekin 3 daqiqalik himoya nutqi "
                    f"aynan {min_w}-{max_w} so'z oralig'ida bo'lishi SHART. "
                    f"Qismlardagi takrorlarni qisqartirib, jami {min_w}-{max_w} so'z oralig'iga keltiring."
                )
            prompt_cur = f"{base_user_prompt}\n\nDIQQAT ({attempt + 1}-qayta urinish): {hint}"

    return {
        "mavzu": topic,
        "muallif": author,
        "muassasa": institution,
        "davomiylik_daqiqa": davomiylik_daqiqa,
        "kutilgan_soz_oraligi": [min_w, max_w],
        "nutq": parts_out,
        "soz_soni": word_count,
        "ogohlantirish": advice,
    }


def format_defense_speech_sections(speech_data: dict[str, Any]) -> list[str]:
    """
    Himoya nutqini Telegram'da qismlarga bo'lib ko'rsatish uchun bloklar ro'yxatini qaytaradi.
    Har bir qismda [pauza] va [slaydga ishora] belgilari ko'rinib turadi.
    """
    topic = str(speech_data.get("mavzu") or "Himoya nutqi").strip()
    author = str(speech_data.get("muallif") or "").strip()
    words = speech_data.get("soz_soni", 0)
    parts = speech_data.get("nutq") if isinstance(speech_data.get("nutq"), list) else []
    advice = str(speech_data.get("ogohlantirish") or "").strip()

    blocks: list[str] = [
        f"🎤 <b>Himoya nutqi:</b> {topic}\n👤 <i>{author}</i> | 📊 <b>{words} so'z</b> (~3 daqiqa)"
    ]

    for idx, p in enumerate(parts, start=1):
        if not isinstance(p, dict):
            continue
        nomi = str(p.get("nomi") or p.get("qism") or f"{idx}-qism").strip()
        sec = p.get("taxminiy_soniya") or 20
        ishora_raw = str(p.get("slayd_ishora") or "").strip()
        ishora_tag = f"[slaydga ishora: {ishora_raw}]" if ishora_raw else "[slaydga ishora: umumiy]"
        matn = str(p.get("matn") or "").strip()
        if "[pauza]" not in matn.lower():
            matn = f"{matn} [pauza]".strip()

        blocks.append(f"<b>{idx}. {nomi}</b> (<i>~{sec} s</i>) {ishora_tag}\n{matn} [pauza]")

    if advice:
        blocks.append(f"⚠️ <b>Notiqlik maslahatlari:</b>\n{advice} [pauza]")

    return blocks


def build_defense_speech_docx(
    speech_data: dict[str, Any],
    output_path: str | Path = "himoya_nutqi.docx",
) -> str:
    """Himoya nutqini .docx formatida saqlaydi."""
    doc = Document()
    for section in doc.sections:
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)

    topic = str(speech_data.get("mavzu") or "Himoya nutqi").strip()
    author = str(speech_data.get("muallif") or "").strip()
    institution = str(speech_data.get("muassasa") or "").strip()
    words = speech_data.get("soz_soni", 0)
    parts = speech_data.get("nutq") if isinstance(speech_data.get("nutq"), list) else []
    advice = str(speech_data.get("ogohlantirish") or "").strip()

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(f"HIMOYA NUTQI — {topic}")
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(15)
    r_title.bold = True

    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_meta = p_meta.add_run(f"Muallif: {author} | Muassasa: {institution} | Hajmi: {words} so'z")
    r_meta.font.name = "Times New Roman"
    r_meta.font.size = Pt(11)

    for idx, p in enumerate(parts, start=1):
        if not isinstance(p, dict):
            continue
        nomi = str(p.get("nomi") or p.get("qism") or f"{idx}-qism").strip()
        sec = p.get("taxminiy_soniya") or 20
        ishora_raw = str(p.get("slayd_ishora") or "").strip()
        ishora_tag = f"[slaydga ishora: {ishora_raw}]" if ishora_raw else "[slaydga ishora: umumiy]"
        matn = str(p.get("matn") or "").strip()
        if "[pauza]" not in matn.lower():
            matn = f"{matn} [pauza]".strip()

        p_hdr = doc.add_paragraph()
        r_hdr = p_hdr.add_run(f"{idx}. {nomi} (~{sec} s) {ishora_tag}")
        r_hdr.font.name = "Times New Roman"
        r_hdr.font.size = Pt(12)
        r_hdr.bold = True

        p_body = doc.add_paragraph()
        r_body = p_body.add_run(matn)
        r_body.font.name = "Times New Roman"
        r_body.font.size = Pt(12)

    if advice:
        p_adv_title = doc.add_paragraph()
        r_adv_t = p_adv_title.add_run("Notiqlik bo'yicha maslahatlar:")
        r_adv_t.font.name = "Times New Roman"
        r_adv_t.font.size = Pt(12)
        r_adv_t.bold = True

        p_adv = doc.add_paragraph()
        r_adv = p_adv.add_run(advice)
        r_adv.font.name = "Times New Roman"
        r_adv.font.size = Pt(11)

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return str(out_file)

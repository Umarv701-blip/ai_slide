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

logger = logging.getLogger("ai_slide_bot.extras.case_study")

MIN_CASES = 2
MAX_CASES = 3
VERIFY_WARNING_TEXT = "Keysni foydalanishdan oldin rasmiy manbada tekshiring"

CASE_STUDY_SYSTEM_EXTRA: str = (
    "Faqat mavjudligiga to'liq ishonadigan, keng tanilgan va tekshirilishi mumkin "
    "bo'lgan real holatlarni keltiring. Ishonchingiz komil bo'lmasa, misol keltirmang. "
    "Raqamni faqat aniq yili va manbasi bilan bering; aks holda raqamsiz sifat tavsifi bering."
)

CASE_STUDY_USER_TEMPLATE: str = """MAVZU: {mavzu}  TAHLIL: {tahlil_json}
2-3 ta real case study yarating (iloji bo'lsa biri xalqaro, biri O'zbekistondan). JSON:
{"keyslar": [{"nomi": "", "joy": "davlat/tashkilot", "yil": "", "muammo": "2-3 gap", "yechim": "2-3 gap", "natija": "2-3 gap, raqamli bo'lsa yili va manbasi bilan", "saboq": "1-2 gap, mavzu bilan bog'liq", "manba": "tashkilot yoki nashr nomi, aniq bilsangiz", "ishonch": "yuqori | orta | past", "tekshirish_kerak": true}]}
Ishonchingiz 'past' bo'lsa shu keysni umuman qo'shmang. Hech bo'lmaganda 2 ta keys bera olmasangiz, {"mos_emas": true, "sabab": "ishonchli real misol topilmadi"} qaytaring."""


class CaseStudyError(Exception):
    """Case study yaratishda yuzaga keladigan xatolik."""


def _extract_json_text(raw_text: str) -> str:
    cleaned = (raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1].strip()
    return cleaned.strip()


def _extract_grounding_urls(response: Any) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        meta = getattr(cand, "grounding_metadata", None)
        chunks = getattr(meta, "grounding_chunks", None) or []
        for ch in chunks:
            web = getattr(ch, "web", None)
            uri = str(getattr(web, "uri", "") or "").strip()
            if uri and uri.startswith(("http://", "https://")) and uri not in seen:
                seen.add(uri)
                urls.append(uri)
    return urls


def _call_genai_sync(
    system_prompt: str,
    user_prompt: str,
    model_name: str,
    api_key: str,
    use_grounding: bool = True,
) -> tuple[str, list[str]]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)

    if use_grounding:
        try:
            grounding_tool = types.Tool(google_search=types.GoogleSearch())
            resp = client.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    tools=[grounding_tool],
                    temperature=0.3,
                ),
            )
            txt = getattr(resp, "text", None) or ""
            if txt.strip():
                return txt, _extract_grounding_urls(resp)
        except Exception as exc:
            logger.debug("Google Search grounding mavjud emas yoki ishlamadi, oddiy rejim: %s", exc)

    resp = client.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            temperature=0.3,
        ),
    )
    return getattr(resp, "text", None) or "", _extract_grounding_urls(resp)


def _call_legacy_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str) -> tuple[str, list[str]]:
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
    resp = model.generate_content(user_prompt)
    return getattr(resp, "text", None) or "", []


async def _request_case_study_json(system_prompt: str, user_prompt: str) -> tuple[dict[str, Any], list[str]]:
    api_key = _get_api_key()
    if not api_key:
        raise CaseStudyError("GEMINI_API_KEY topilmadi.")
    model_name = _get_gemini_model_name()
    timeout_sec = float(os.environ.get("AI_TIMEOUT_SECONDS") or "90")

    try:
        raw_text, urls = await asyncio.wait_for(
            asyncio.to_thread(_call_genai_sync, system_prompt, user_prompt, model_name, api_key, True),
            timeout=timeout_sec,
        )
    except ModuleNotFoundError:
        raw_text, urls = await asyncio.wait_for(
            asyncio.to_thread(_call_legacy_sync, system_prompt, user_prompt, model_name, api_key),
            timeout=timeout_sec,
        )

    parsed = json.loads(_extract_json_text(raw_text))
    if not isinstance(parsed, dict):
        raise json.JSONDecodeError("Javob JSON obyekt emas.", raw_text, 0)
    return parsed, urls


def _normalize_confidence(raw_conf: Any) -> str | None:
    val = str(raw_conf or "").strip().lower()
    val = val.replace("o'rta", "orta").replace("o‘rta", "orta").replace("oʻrta", "orta")
    if val in ("past", "low", "past daraja"):
        return None
    if val in ("yuqori", "high", "yuqori daraja"):
        return "yuqori"
    if val in ("orta", "medium", "ortacha", "o'rtacha"):
        return "orta"
    return "orta"


def _has_unverified_number(text: str) -> bool:
    return bool(re.search(r"\b\d+(?:[.,]\d+)?\s*(?:%|mlrd|mln|ming|so'm|usd|\$)\b", text or "", flags=re.IGNORECASE))


def _normalize_cases(raw_cases: Any, grounding_urls: list[str]) -> list[dict[str, Any]]:
    if not isinstance(raw_cases, list):
        return []

    out: list[dict[str, Any]] = []
    for raw in raw_cases:
        if not isinstance(raw, dict):
            continue
        conf = _normalize_confidence(raw.get("ishonch"))
        if conf is None:
            # Ishonch 'past' bo'lsa bu keysni umuman qo'shmaymiz
            continue

        nomi = " ".join(str(raw.get("nomi") or "").strip().split())
        joy = " ".join(str(raw.get("joy") or "").strip().split())
        yil = " ".join(str(raw.get("yil") or "").strip().split())
        muammo = " ".join(str(raw.get("muammo") or "").strip().split())
        yechim = " ".join(str(raw.get("yechim") or "").strip().split())
        natija = " ".join(str(raw.get("natija") or "").strip().split())
        saboq = " ".join(str(raw.get("saboq") or "").strip().split())
        manba = " ".join(str(raw.get("manba") or "").strip().split())

        if not (nomi and muammo and yechim and natija and saboq):
            continue

        # Raqamli natija berilgan bo'lsa-yu yili/manbasi ko'rsatilmagan bo'lsa, ishonchni o'rta darajaga tushiramiz
        has_year = bool(re.search(r"\b(?:19|20)\d{2}\b", f"{yil} {natija}"))
        if _has_unverified_number(natija) and (not has_year or not manba):
            conf = "orta"

        raw_verify = raw.get("tekshirish_kerak")
        verify_needed = bool(raw_verify) if isinstance(raw_verify, bool) else True
        if conf == "orta":
            verify_needed = True

        havolalar = list(grounding_urls[:3])

        out.append(
            {
                "nomi": nomi,
                "joy": joy or "Ko'rsatilmagan",
                "yil": yil or "Ko'rsatilmagan",
                "muammo": muammo,
                "yechim": yechim,
                "natija": natija,
                "saboq": saboq,
                "manba": manba or "Rasmiy manbani aniqlash kerak",
                "ishonch": conf,
                "tekshirish_kerak": verify_needed,
                "ogohlantirish": VERIFY_WARNING_TEXT,
                "havolalar": havolalar,
            }
        )
        if len(out) >= MAX_CASES:
            break

    return out


async def generate_case_studies(
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    mavzu: str = "",
    daraja: str = "bakalavr",
) -> dict[str, Any]:
    """
    Kamida 2 ta (maksimum 3 ta) ishonchli real case study yaratadi.
    Ishonchli misollar yetarli bo'lmasa, mos_emas=True qaytaradi.
    """
    level = _normalize_daraja(daraja)
    analysis = tahlil_json if isinstance(tahlil_json, dict) else {}
    _ = konsepsiya_json  # Kirish interfeysi mosligi uchun qabul qilinadi

    topic = " ".join((mavzu or analysis.get("mavzu") or "Tanlangan mavzu").strip().split())
    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{CASE_STUDY_SYSTEM_EXTRA}"
    user_prompt = (
        CASE_STUDY_USER_TEMPLATE.replace("{mavzu}", topic)
        .replace("{tahlil_json}", json.dumps(analysis, ensure_ascii=False, indent=2))
    )

    parsed, urls = await _request_case_study_json(system_prompt, user_prompt)

    if parsed.get("mos_emas") is True:
        return {
            "mavzu": topic,
            "mos_emas": True,
            "sabab": str(parsed.get("sabab") or "Ishonchli real misol topilmadi").strip(),
            "keyslar": [],
            "havolalar": urls,
        }

    cases = _normalize_cases(parsed.get("keyslar"), urls)
    if len(cases) < MIN_CASES:
        return {
            "mavzu": topic,
            "mos_emas": True,
            "sabab": "Ishonchli real misol topilmadi (kamida 2 ta ishonchli keys talab etiladi).",
            "keyslar": cases,
            "havolalar": urls,
        }

    low_conf_count = sum(1 for c in cases if c.get("ishonch") == "past")
    verify_count = sum(1 for c in cases if c.get("tekshirish_kerak") is True)
    alohida_ogohlantirish = (low_conf_count > 0) or (verify_count >= 2)

    return {
        "mavzu": topic,
        "mos_emas": False,
        "keyslar": cases,
        "havolalar": urls,
        "alohida_ogohlantirish": alohida_ogohlantirish,
    }


def format_case_study_blocks(case_data: dict[str, Any]) -> list[str]:
    """
    Case study natijalarini Telegram'da yuborish uchun bloklar ro'yxatini qaytaradi.
    Har keys ostida ishonch darajasi va majburiy tekshirish ogohlantirishi ko'rinadi.
    """
    topic = str(case_data.get("mavzu") or "Case study").strip()
    if case_data.get("mos_emas") is True:
        reason = str(case_data.get("sabab") or "Ishonchli real misol topilmadi").strip()
        return [
            f"💼 <b>Case study — {topic}</b>\n"
            f"⚠️ <b>Holat:</b> {reason}\n"
            f"<i>{VERIFY_WARNING_TEXT}.</i>"
        ]

    cases = case_data.get("keyslar") if isinstance(case_data.get("keyslar"), list) else []
    blocks: list[str] = [f"💼 <b>Case study (Real misollar):</b> {topic} ({len(cases)} ta)"]

    if case_data.get("alohida_ogohlantirish") is True:
        blocks.append(
            "⚠️ <b>DIQQAT:</b> Ayrim keyslar bo'yicha ma'lumotlar tekshirishni talab qiladi "
            "(ishonch darajasi o'rta yoki qo'shimcha tasdiq zarur). "
            f"<b>{VERIFY_WARNING_TEXT}.</b>"
        )

    for idx, c in enumerate(cases, start=1):
        if not isinstance(c, dict):
            continue
        nomi = str(c.get("nomi") or f"{idx}-keys").strip()
        joy = str(c.get("joy") or "").strip()
        yil = str(c.get("yil") or "").strip()
        muammo = str(c.get("muammo") or "").strip()
        yechim = str(c.get("yechim") or "").strip()
        natija = str(c.get("natija") or "").strip()
        saboq = str(c.get("saboq") or "").strip()
        manba = str(c.get("manba") or "").strip()
        ishonch = str(c.get("ishonch") or "orta").strip()
        ishonch_label = "o'rta" if ishonch == "orta" else ishonch
        warn = str(c.get("ogohlantirish") or VERIFY_WARNING_TEXT).strip()
        links = c.get("havolalar") if isinstance(c.get("havolalar"), list) else []

        txt = (
            f"<b>{idx}. {nomi}</b> ({joy} | {yil})\n"
            f"• <b>Muammo:</b> {muammo}\n"
            f"• <b>Yechim:</b> {yechim}\n"
            f"• <b>Natija:</b> {natija}\n"
            f"• <b>Saboq:</b> {saboq}\n"
            f"• <b>Manba:</b> {manba}\n"
            f"⚠️ Ishonch: {ishonch_label}\n"
            f"<i>{warn}.</i>"
        )
        if links:
            txt += "\n🔗 Havolalar: " + ", ".join(str(u) for u in links[:2])
        blocks.append(txt)

    return blocks


def build_case_study_docx(
    case_data: dict[str, Any],
    output_path: str | Path = "case_study.docx",
) -> str:
    """Case study natijalarini .docx formatida saqlaydi."""
    doc = Document()
    for section in doc.sections:
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)

    topic = str(case_data.get("mavzu") or "Case study").strip()
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(f"CASE STUDY (REAL MISOLLAR) — {topic}")
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(15)
    r_title.bold = True

    if case_data.get("mos_emas") is True:
        p_empty = doc.add_paragraph()
        r_empty = p_empty.add_run(
            f"Holat: {case_data.get('sabab') or 'Ishonchli real misol topilmadi'}. {VERIFY_WARNING_TEXT}."
        )
        r_empty.font.name = "Times New Roman"
        r_empty.font.size = Pt(12)
    else:
        cases = case_data.get("keyslar") if isinstance(case_data.get("keyslar"), list) else []
        for idx, c in enumerate(cases, start=1):
            if not isinstance(c, dict):
                continue
            ishonch = str(c.get("ishonch") or "orta").strip()
            ishonch_label = "o'rta" if ishonch == "orta" else ishonch

            p_hdr = doc.add_paragraph()
            r_hdr = p_hdr.add_run(f"{idx}. {c.get('nomi', '')} ({c.get('joy', '')} | {c.get('yil', '')})")
            r_hdr.font.name = "Times New Roman"
            r_hdr.font.size = Pt(12)
            r_hdr.bold = True

            for lbl, key in (
                ("Muammo", "muammo"),
                ("Yechim", "yechim"),
                ("Natija", "natija"),
                ("Saboq", "saboq"),
                ("Manba", "manba"),
            ):
                p_line = doc.add_paragraph()
                r_line = p_line.add_run(f"{lbl}: {c.get(key, '')}")
                r_line.font.name = "Times New Roman"
                r_line.font.size = Pt(11)

            p_w = doc.add_paragraph()
            r_w = p_w.add_run(f"Ishonch: {ishonch_label} | {VERIFY_WARNING_TEXT}.")
            r_w.font.name = "Times New Roman"
            r_w.font.size = Pt(11)
            r_w.italic = True

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return str(out_file)

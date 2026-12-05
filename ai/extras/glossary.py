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

logger = logging.getLogger("ai_slide_bot.extras.glossary")

GLOSSARY_MIN_TERMS = 15
GLOSSARY_MAX_TERMS = 20

GLOSSARY_SYSTEM_EXTRA: str = (
    "Siz terminologiya muharririsiz. Izohlar oddiy tilda, aniq va qisqa bo'lsin."
)

GLOSSARY_USER_TEMPLATE: str = """MAVZU: {mavzu}  DARAJA: {daraja}  ASOSIY TERMINLAR: {terminlar_json}
15-20 terminli glossariy yarating: avval berilgan terminlarni, so'ng mavzu uchun zarur qo'shimcha terminlarni kiriting. JSON:
{"glossariy": [{"termin": "", "izoh": "25 so'zdan oshmasin, oddiy tilda", "misol": "qisqa misol yoki ''", "inglizcha": "faqat to'liq ishonchingiz komil bo'lsa, aks holda ''"}]}
Izohlar bir-biriga zid bo'lmasin va terminlar tahlildagi talqinga mos bo'lsin."""


class GlossaryGenerationError(Exception):
    """Glossariy yaratishda yuzaga keladigan xatolik."""


def count_glossary_words(text: str) -> int:
    tokens = re.findall(r"\b\w+(?:['’`-]\w+)*\b", text or "", flags=re.UNICODE)
    return len(tokens) if tokens else len((text or "").split())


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


async def _request_glossary_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise GlossaryGenerationError("GEMINI_API_KEY topilmadi.")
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


def _extract_base_terms(tahlil_json: dict[str, Any] | None) -> list[str]:
    if not isinstance(tahlil_json, dict):
        return []
    raw_terms = tahlil_json.get("terminlar")
    if not isinstance(raw_terms, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in raw_terms:
        if isinstance(item, dict):
            term = " ".join(str(item.get("termin") or item.get("nomi") or item.get("term") or "").strip().split())
        else:
            term = " ".join(str(item or "").strip().split())
        if term:
            key = term.lower()
            if key not in seen:
                seen.add(key)
                result.append(term)
    return result


def sort_glossary_uzbek(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Glossariy terminlarini o'zbek lotin alifbosi tartibida saralaydi."""
    return sorted(
        items,
        key=lambda x: str(x.get("termin") or "").strip().lower(),
    )


def _normalize_glossary_entries(
    raw_items: Any,
    base_terms: list[str],
    topic: str,
) -> list[dict[str, Any]]:
    parsed_map: dict[str, dict[str, str]] = {}
    extra_entries: list[dict[str, str]] = []

    if isinstance(raw_items, list):
        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            term = " ".join(str(raw.get("termin") or "").strip().split())
            if not term:
                continue
            izoh = _limit_words(str(raw.get("izoh") or "").strip(), 25)
            misol = _limit_words(str(raw.get("misol") or "").strip(), 18)
            inglizcha = " ".join(str(raw.get("inglizcha") or "").strip().split())
            if not izoh:
                izoh = f"{term} — «{topic}» mavzusiga oid asosiy tushuncha."
            entry = {
                "termin": term,
                "izoh": izoh,
                "misol": misol,
                "inglizcha": inglizcha,
            }
            low_t = term.lower()
            if low_t not in parsed_map:
                parsed_map[low_t] = entry
                extra_entries.append(entry)

    ordered_combined: list[dict[str, Any]] = []
    used_keys: set[str] = set()

    for bt in base_terms:
        k = bt.lower()
        if k in used_keys:
            continue
        used_keys.add(k)
        if k in parsed_map:
            item = dict(parsed_map[k])
            item["termin"] = bt
            ordered_combined.append(item)
        else:
            ordered_combined.append(
                {
                    "termin": bt,
                    "izoh": _limit_words(f"{bt} — «{topic}» mavzusidagi muhim tushuncha.", 25),
                    "misol": f"«{topic}» tahlilida {bt} tushunchasi qo'llaniladi.",
                    "inglizcha": "",
                }
            )

    for ent in extra_entries:
        k = ent["termin"].lower()
        if k in used_keys:
            continue
        used_keys.add(k)
        ordered_combined.append(dict(ent))
        if len(ordered_combined) >= GLOSSARY_MAX_TERMS:
            break

    fallback_suffixes = [
        ("Tahlil mezoni", "Jarayon yoki natijani baholash uchun qo'llaniladigan asosiy ko'rsatkich."),
        ("Samaradorlik", "Sarflangan resurs va olingan foydali natija o'rtasidagi nisbat."),
        ("Strategik yondashuv", "Uzoq muddatli maqsadlarga yo'naltirilgan tizimli reja va harakat."),
        ("Barqarorlik", "Tizimning o'zgarishlarga bardosh berib, barqaror ishlash xususiyati."),
        ("Innovatsiya", "Amaliyotga tatbiq etiladigan yangi g'oya, usul yoki texnologiya."),
        ("Monitoring", "Jarayon holatini muntazam kuzatish va baholash tizimi."),
        ("Risk boshqaruvi", "Ehtimoliy xatarlarni aniqlash, baholash va kamaytirish jarayoni."),
        ("Resurs taqsimoti", "Mavjud mablag', vaqt va imkoniyatlarni maqsadli taqsimlash."),
        ("Indikator", "Holat yoki o'zgarishni ko'rsatuvchi o'lchovli belgi."),
        ("Integratsiya", "Alohida qismlarni yagona tizimga samarali birlashtirish jarayoni."),
        ("Optimizatsiya", "Jarayon yoki tuzilmani eng maqbul holatga keltirish."),
        ("Prognozlash", "Tahlil asosida kelgusi holat yoki ko'rsatkichni oldindan baholash."),
        ("Reglament", "Faoliyatni tartibga soluvchi aniq qoidalar va bosqichlar tartibi."),
        ("Standartlashuv", "Yagona sifat mezonlari va talablarini belgilash jarayoni."),
        ("Audit", "Tizim yoki natijalarning belgilangan talablarga mosligini tekshirish."),
        ("Sinergetik samara", "Birgalikdagi ta'sir natijasida alohida qismlar yig'indisidan yuqori natija."),
        ("KPI", "Asosiy samaradorlik ko'rsatkichi."),
        ("Metodika", "Vazifani bajarishning aniq usul va vositalar majmui."),
        ("Transformatsiya", "Tizim yoki jarayonning sifat jihatdan yangilanishi."),
        ("Validatsiya", "Natija yoki modelning amaliy ishonchliligini tasdiqlash."),
    ]

    for f_term, f_desc in fallback_suffixes:
        if len(ordered_combined) >= GLOSSARY_MIN_TERMS:
            break
        k = f_term.lower()
        if k not in used_keys:
            used_keys.add(k)
            ordered_combined.append(
                {
                    "termin": f_term,
                    "izoh": _limit_words(f_desc, 25),
                    "misol": f"«{topic}» yo'nalishida {f_term.lower()} amaliy ahamiyatga ega.",
                    "inglizcha": "",
                }
            )

    return sort_glossary_uzbek(ordered_combined[:GLOSSARY_MAX_TERMS])


async def generate_glossary(
    tahlil_json: dict[str, Any] | None = None,
    daraja: str = "bakalavr",
    mavzu: str = "",
    max_retries: int = 1,
) -> dict[str, Any]:
    """
    15-20 terminli glossariyni yaratadi va o'zbek lotin alifbosi tartibida saralaydi.
    """
    analysis = tahlil_json if isinstance(tahlil_json, dict) else {}
    level = _normalize_daraja(daraja)
    topic = " ".join((mavzu or analysis.get("mavzu") or "Tanlangan mavzu").strip().split())
    base_terms = _extract_base_terms(analysis)

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{GLOSSARY_SYSTEM_EXTRA}"
    base_prompt = (
        GLOSSARY_USER_TEMPLATE.replace("{mavzu}", topic)
        .replace("{daraja}", level)
        .replace("{terminlar_json}", json.dumps(base_terms, ensure_ascii=False))
    )

    entries: list[dict[str, Any]] = []
    prompt_cur = base_prompt

    for attempt in range(max_retries + 1):
        parsed = await _request_glossary_json(system_prompt, prompt_cur)
        cand = _normalize_glossary_entries(parsed.get("glossariy"), base_terms, topic)
        entries = cand
        if GLOSSARY_MIN_TERMS <= len(entries) <= GLOSSARY_MAX_TERMS:
            break
        if attempt < max_retries:
            prompt_cur = (
                f"{base_prompt}\n\nDIQQAT: Glossariyda kamida {GLOSSARY_MIN_TERMS} ta va "
                f"ko'pi bilan {GLOSSARY_MAX_TERMS} ta termin bo'lsin, har bir izoh 25 so'zdan oshmasin."
            )

    if not (GLOSSARY_MIN_TERMS <= len(entries) <= GLOSSARY_MAX_TERMS):
        raise GlossaryGenerationError(
            f"Glossariy {GLOSSARY_MIN_TERMS}-{GLOSSARY_MAX_TERMS} termin oralig'ida shakllanmadi ({len(entries)})."
        )

    return {
        "mavzu": topic,
        "daraja": level,
        "jami_terminlar": len(entries),
        "glossariy": entries,
    }


def format_glossary_list_lines(glossary_data: dict[str, Any]) -> list[str]:
    """Glossariyni Telegram'da ro'yxat ko'rinishida yuborish uchun qatorlar qaytaradi."""
    topic = str(glossary_data.get("mavzu") or "Glossariy").strip()
    total = glossary_data.get("jami_terminlar", 0)
    items = glossary_data.get("glossariy") if isinstance(glossary_data.get("glossariy"), list) else []

    lines: list[str] = [
        f"📖 <b>Glossariy:</b> {topic} ({total} ta termin, alifbo tartibida)",
        "",
    ]
    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        termin = str(item.get("termin") or "").strip()
        izoh = str(item.get("izoh") or "").strip()
        misol = str(item.get("misol") or "").strip()
        inglizcha = str(item.get("inglizcha") or "").strip()

        en_part = f" <i>({inglizcha})</i>" if inglizcha else ""
        line = f"{idx}. <b>{termin}</b>{en_part} — {izoh}"
        if misol:
            line += f"\n    <i>Misol:</i> {misol}"
        lines.append(line)

    return lines


def build_glossary_docx(
    glossary_data: dict[str, Any],
    output_path: str | Path = "glossariy.docx",
) -> str:
    """Glossariyni 'Termin | Izoh | Misol' ustunli .docx jadval ko'rinishida saqlaydi."""
    doc = Document()
    for section in doc.sections:
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)

    topic = str(glossary_data.get("mavzu") or "Glossariy").strip()
    total = glossary_data.get("jami_terminlar", 0)
    items = glossary_data.get("glossariy") if isinstance(glossary_data.get("glossariy"), list) else []

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(f"GLOSSARIY — {topic}")
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(15)
    r_title.bold = True

    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_meta = p_meta.add_run(f"Jami terminlar: {total} ta (alifbo tartibida)")
    r_meta.font.name = "Times New Roman"
    r_meta.font.size = Pt(11)

    table = doc.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    headers = ("Termin", "Izoh", "Misol")
    hdr_cells = table.rows[0].cells
    for i, h_text in enumerate(headers):
        hdr_cells[i].text = h_text

    for item in items:
        if not isinstance(item, dict):
            continue
        termin = str(item.get("termin") or "").strip()
        inglizcha = str(item.get("inglizcha") or "").strip()
        izoh = str(item.get("izoh") or "").strip()
        misol = str(item.get("misol") or "").strip()

        term_cell = f"{termin} ({inglizcha})" if inglizcha else termin
        row_cells = table.add_row().cells
        row_cells[0].text = term_cell
        row_cells[1].text = izoh
        row_cells[2].text = misol

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return str(out_file)

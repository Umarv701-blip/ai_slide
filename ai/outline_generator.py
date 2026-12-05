# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\outline_generator.py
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
from ai.prompts.outline import OUTLINE_SYSTEM_EXTRA, OUTLINE_USER_TEMPLATE

load_dotenv()

logger = logging.getLogger("ai_slide_bot.outline_generator")

CHAPTER_SPECS: tuple[tuple[str, str, str, list[tuple[str, str]]], ...] = (
    (
        "bob1",
        "I bob. Nazariy asoslar",
        "Mavzuning nazariy-metodologik asoslari va asosiy tushunchalar yoritiladi.",
        [
            ("1.1", "Mavzuning nazariy asoslari va tushunchalar apparati"),
            ("1.2", "Xalqaro nazariy yondashuvlar va ilmiy qarashlar"),
            ("1.3", "Tadqiqot metodologiyasi va tahlil mezonlari"),
        ],
    ),
    (
        "bob2",
        "II bob. Tahlil va amaliy holat (O'zbekiston)",
        "O'zbekistondagi joriy amaliy holat, ko'rsatkichlar va tizimli tahlil keltiriladi.",
        [
            ("2.1", "O'zbekistonda soha rivojining joriy holati va dinamikasi"),
            ("2.2", "Amaliy ko'rsatkichlar va statistik ma'lumotlar tahlili"),
            ("2.3", "Amaliyotda kuzatilayotgan tendensiyalar va omillar"),
        ],
    ),
    (
        "bob3",
        "III bob. Muammolar, yechimlar va takliflar",
        "Aniqlangan muammolar, ularni bartaraf etish yo'llari va amaliy takliflar asoslanadi.",
        [
            ("3.1", "Sohadagi dolzarb muammolar va cheklovlar"),
            ("3.2", "Muammolarni bartaraf etishning amaliy mexanizmlari"),
            ("3.3", "Istiqboldagi ilmiy-amaliy taklif va tavsiyalar"),
        ],
    ),
)


class OutlineGenerationError(Exception):
    """Mundarija yaratishda yuzaga keladigan xatolik."""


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


async def _request_outline_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise OutlineGenerationError("GEMINI_API_KEY topilmadi.")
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


def _normalize_intro_elements(raw_intro: Any, work_type: str, mavzu: str, konsepsiya: dict[str, Any]) -> dict[str, Any]:
    src = raw_intro if isinstance(raw_intro, dict) else {}
    zanjir = konsepsiya.get("zanjir") if isinstance(konsepsiya.get("zanjir"), dict) else {}

    def _get_zanjir_text(key: str, default_val: str) -> str:
        node = zanjir.get(key)
        if isinstance(node, dict):
            return str(node.get("mazmun") or node.get("sarlavha") or default_val).strip()
        return default_val

    vazifalar_raw = src.get("vazifalar")
    vazifalar = [str(v).strip() for v in vazifalar_raw if str(v).strip()][:5] if isinstance(vazifalar_raw, list) else []
    if len(vazifalar) < 3:
        vazifalar = [
            f"«{mavzu}» bo'yicha nazariy asoslarni o'rganish",
            "Amaliy holat va mavjud ko'rsatkichlarni tahlil qilish",
            "Aniqlangan muammolarni bartaraf etish yuzasidan takliflar ishlab chiqish",
        ]

    usullar_raw = src.get("usullar")
    usullar = [str(u).strip() for u in usullar_raw if str(u).strip()][:4] if isinstance(usullar_raw, list) else []
    if len(usullar) < 3:
        usullar = ["Tizimli tahlil", "Qiyosiy tahlil", "Umumlashtirish va sintez"]

    ilmiy_yangilik = ""
    if work_type == "diplom":
        ilmiy_yangilik = str(src.get("ilmiy_yangilik") or "").strip()
        if not ilmiy_yangilik:
            ilmiy_yangilik = _get_zanjir_text(
                "yechim",
                f"«{mavzu}» yuzasidan mualliflik tahliliy yondashuvi va amaliy mexanizmi asoslandi.",
            )

    return {
        "dolzarblik": str(src.get("dolzarblik") or _get_zanjir_text("tasir", f"«{mavzu}» mavzusining dolzarbligi asoslanadi.")).strip(),
        "muammo": str(src.get("muammo") or _get_zanjir_text("muammo", "Sohada mavjud tizimli muammo.")).strip(),
        "maqsad": str(src.get("maqsad") or str(konsepsiya.get("bosh_tezis") or f"«{mavzu}» ni har tomonlama tadqiq etish.")).strip(),
        "vazifalar": vazifalar,
        "obyekt": str(src.get("obyekt") or f"«{mavzu}» jarayonlari").strip(),
        "predmet": str(src.get("predmet") or f"«{mavzu}» doirasidagi munosabatlar va mexanizmlar").strip(),
        "usullar": usullar,
        "ilmiy_yangilik": ilmiy_yangilik,
        "amaliy_ahamiyat": str(src.get("amaliy_ahamiyat") or _get_zanjir_text("natija", "Tadqiqot xulosalaridan amaliyotda foydalanish mumkin.")).strip(),
    }


def _find_matching_chapter_item(mundarija_list: list[Any], idx: int, prefix_char: str) -> dict[str, Any]:
    for item in mundarija_list:
        if isinstance(item, dict):
            b_title = str(item.get("bolim") or "").strip().lower()
            if b_title.startswith(f"{prefix_char.lower()} bob") or b_title.startswith(f"{prefix_char.lower()}-bob"):
                return item
    chapter_candidates = [
        item
        for item in mundarija_list
        if isinstance(item, dict)
        and "bob" in str(item.get("bolim") or "").strip().lower()
        and isinstance(item.get("paragraflar"), list)
    ]
    if idx < len(chapter_candidates):
        return chapter_candidates[idx]
    return {}


def _normalize_chapter_paragraphs(raw_paras: Any, ch_num: int, defaults: list[tuple[str, str]]) -> list[dict[str, str]]:
    items = [p for p in raw_paras if isinstance(p, dict)] if isinstance(raw_paras, list) else []
    result: list[dict[str, str]] = []
    for p_idx in range(3):
        expected_code, default_title = defaults[p_idx]
        src = items[p_idx] if p_idx < len(items) else {}
        nomer = str(src.get("nomer") or expected_code).strip() or expected_code
        sarlavha = str(src.get("sarlavha") or default_title).strip() or default_title
        yoritiladi = str(
            src.get("yoritiladi") or f"{sarlavha} masalasi {ch_num}-bob doirasida batafsil tahlil qilinadi."
        ).strip()
        result.append(
            {
                "nomer": nomer,
                "sarlavha": sarlavha,
                "yoritiladi": yoritiladi,
            }
        )
    assert len(result) == 3, f"{ch_num}-bobda aynan 3 paragraf bo'lishi shart."
    return result


def _normalize_outline_payload(
    raw: dict[str, Any],
    mavzu: str,
    daraja: str,
    work_type: str,
    tahlil_json: dict[str, Any],
    konsepsiya_json: dict[str, Any],
) -> dict[str, Any]:
    intro = _normalize_intro_elements(raw.get("kirish_elementlari"), work_type, mavzu, konsepsiya_json)
    raw_items = raw.get("mundarija") if isinstance(raw.get("mundarija"), list) else []

    kirish_item = next(
        (x for x in raw_items if isinstance(x, dict) and "kirish" in str(x.get("bolim") or "").lower()),
        {},
    )
    xulosa_item = next(
        (x for x in raw_items if isinstance(x, dict) and "xulosa" in str(x.get("bolim") or "").lower()),
        {},
    )
    taklif_item = next(
        (x for x in raw_items if isinstance(x, dict) and ("taklif" in str(x.get("bolim") or "").lower() or "tavsiyalar" in str(x.get("bolim") or "").lower())),
        {},
    )
    ref_item = next(
        (x for x in raw_items if isinstance(x, dict) and "adabiyot" in str(x.get("bolim") or "").lower()),
        {},
    )
    app_item = next(
        (x for x in raw_items if isinstance(x, dict) and "ilova" in str(x.get("bolim") or "").lower()),
        {},
    )

    mundarija: list[dict[str, Any]] = [
        {
            "bolim": "Kirish",
            "izoh": str(kirish_item.get("izoh") or "Mavzuning dolzarbligi, maqsadi, vazifalari, obyekti va predmeti yoritiladi.").strip(),
        }
    ]

    roman_prefixes = ("I", "II", "III")
    for ch_idx, (_, default_ch_title, default_ch_desc, default_paras) in enumerate(CHAPTER_SPECS, start=1):
        src_ch = _find_matching_chapter_item(raw_items, ch_idx - 1, roman_prefixes[ch_idx - 1])
        ch_title = str(src_ch.get("bolim") or default_ch_title).strip() or default_ch_title
        ch_desc = str(src_ch.get("izoh") or default_ch_desc).strip() or default_ch_desc
        paras = _normalize_chapter_paragraphs(src_ch.get("paragraflar"), ch_idx, default_paras)
        mundarija.append(
            {
                "bolim": ch_title,
                "izoh": ch_desc,
                "paragraflar": paras,
            }
        )

    mundarija.extend(
        [
            {
                "bolim": "Xulosa",
                "izoh": str(xulosa_item.get("izoh") or "Tadqiqot davomida olingan asosiy nazariy va amaliy xulosalar umumlashtiriladi.").strip(),
            },
            {
                "bolim": "Taklif va tavsiyalar",
                "izoh": str(taklif_item.get("izoh") or "Aniqlangan muammolarni hal etishga qaratilgan aniq amaliy tavsiyalar beriladi.").strip(),
            },
            {
                "bolim": "Foydalanilgan adabiyotlar",
                "izoh": str(ref_item.get("izoh") or "Normativ-huquqiy hujjatlar, ilmiy monografiyalar, darsliklar va statistik hisobotlar (15-25 manba).").strip(),
            },
            {
                "bolim": "Ilovalar",
                "izoh": str(app_item.get("izoh") or "Tahliliy jadvallar, diagrammalar, sxemalar yoki so'rovnoma namunalari.").strip(),
            },
        ]
    )

    return {
        "mavzu": mavzu,
        "tur": work_type,
        "daraja": daraja,
        "kirish_elementlari": intro,
        "mundarija": mundarija,
    }


async def generate_outline(
    mavzu: str,
    daraja: str = "bakalavr",
    tur: str = "kurs",
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Kurs ishi ('kurs') yoki diplom ishi ('diplom') uchun batafsil mundarija ('Ish rejasi') yaratadi.
    Har bir bobda aynan 3 ta paragraf mavjudligini kafolatlaydi.
    """
    cleaned_topic = " ".join((mavzu or "").strip().split())
    if len(cleaned_topic) < 2:
        raise ValueError("Mavzu matni juda qisqa yoki bo'sh.")

    work_type = (tur or "kurs").strip().lower()
    if work_type not in ("kurs", "diplom"):
        raise ValueError("tur faqat 'kurs' yoki 'diplom' bo'lishi kerak.")

    normalized_level = _normalize_daraja(daraja)
    analysis_data = tahlil_json if isinstance(tahlil_json, dict) else {}
    concept_data = konsepsiya_json if isinstance(konsepsiya_json, dict) else {}

    system_prompt = f"{BASE_RULES.replace('{daraja}', normalized_level)}\n\n{OUTLINE_SYSTEM_EXTRA}"
    user_prompt = (
        OUTLINE_USER_TEMPLATE.replace("{mavzu}", cleaned_topic)
        .replace("{tur}", work_type)
        .replace("{daraja}", normalized_level)
        .replace("{tahlil_json}", json.dumps(analysis_data, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(concept_data, ensure_ascii=False, indent=2))
    )

    raw_data: dict[str, Any] = {}
    for attempt in range(2):
        try:
            prompt_to_send = (
                user_prompt
                if attempt == 0
                else (
                    f"{user_prompt}\n\nQo'shimcha talab: Faqat JSON qaytaring va I, II, III boblarning "
                    "har birida aynan 3 tadan paragraf (1.1-1.3, 2.1-2.3, 3.1-3.3) bo'lsin."
                )
            )
            raw_data = await _request_outline_json(system_prompt, prompt_to_send)
            break
        except Exception as exc:
            if attempt == 1:
                logger.warning("Mundarija JSON xatosi (%s), tuzilmaviy reja shakllantiriladi.", exc)

    return _normalize_outline_payload(
        raw=raw_data,
        mavzu=cleaned_topic,
        daraja=normalized_level,
        work_type=work_type,
        tahlil_json=analysis_data,
        konsepsiya_json=concept_data,
    )


def format_outline_telegram_preview(outline: dict[str, Any]) -> str:
    """Botda ko'rinadigan qisqa va tartibli ish rejasi matnini qaytaradi."""
    work_label = "Diplom ishi" if outline.get("tur") == "diplom" else "Kurs ishi"
    lines: list[str] = [
        f"📘 <b>Ish rejasi ({work_label})</b>",
        f"<b>Mavzu:</b> {outline.get('mavzu', '')}",
        "",
    ]

    intro = outline.get("kirish_elementlari") if isinstance(outline.get("kirish_elementlari"), dict) else {}
    if intro.get("maqsad"):
        lines.append(f"🎯 <b>Maqsad:</b> {intro['maqsad']}")
    if intro.get("ilmiy_yangilik"):
        lines.append(f"🔬 <b>Ilmiy yangilik:</b> {intro['ilmiy_yangilik']}")
    lines.append("")

    for item in outline.get("mundarija") or []:
        if not isinstance(item, dict):
            continue
        bolim = str(item.get("bolim") or "").strip()
        lines.append(f"• <b>{bolim}</b>")
        paras = item.get("paragraflar")
        if isinstance(paras, list):
            for p in paras[:3]:
                if isinstance(p, dict):
                    lines.append(f"   {p.get('nomer', '')} {p.get('sarlavha', '')}")

    return "\n".join(lines).strip()


def build_outline_keyboard(session_id: str = "default") -> InlineKeyboardMarkup:
    """Mundarija ostidagi ikki asosiy tugmani qaytaradi."""
    safe_sid = re.sub(r"[^A-Za-z0-9_-]", "", str(session_id or "default"))[:32] or "default"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📄 Faylni olish", callback_data=f"outline_file:{safe_sid}"),
                InlineKeyboardButton(text="✍️ Paragraf matnini yozish", callback_data=f"outline_para:{safe_sid}"),
            ]
        ]
    )


def build_outline_docx(
    outline: dict[str, Any],
    output_path: str | Path = "ish_rejasi.docx",
    muallif: str = "",
    muassasa: str = "",
) -> str:
    """Mundarija va kirish elementlarini raqamlangan ierarxik ko'rinishda (Times New Roman 14) .docx ga yozadi."""
    doc = Document()

    for section in doc.sections:
        section.left_margin = Cm(3.0)
        section.right_margin = Cm(1.5)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(14)

    work_label = "DIPLOM ISHI REJASI" if outline.get("tur") == "diplom" else "KURS ISHI REJASI"
    topic_val = str(outline.get("mavzu") or "Mavzu").strip()
    level_val = str(outline.get("daraja") or "bakalavr").strip()

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.line_spacing = 1.5
    r_title = p_title.add_run(f"{work_label}\n«{topic_val}»")
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(14)
    r_title.bold = True

    meta_parts: list[str] = [f"Bosqich: {level_val}"]
    if (muallif or "").strip():
        meta_parts.append(f"Muallif: {muallif.strip()}")
    if (muassasa or "").strip():
        meta_parts.append(f"Muassasa: {muassasa.strip()}")

    p_meta = doc.add_paragraph()
    p_meta.paragraph_format.line_spacing = 1.5
    p_meta.paragraph_format.first_line_indent = Cm(1.25)
    r_meta = p_meta.add_run(" | ".join(meta_parts))
    r_meta.font.name = "Times New Roman"
    r_meta.font.size = Pt(14)

    # Kirish elementlari bo'limi
    intro = outline.get("kirish_elementlari") if isinstance(outline.get("kirish_elementlari"), dict) else {}
    p_ih = doc.add_paragraph()
    p_ih.paragraph_format.line_spacing = 1.5
    p_ih.paragraph_format.space_before = Pt(8)
    r_ih = p_ih.add_run("Kirish elementlari")
    r_ih.font.name = "Times New Roman"
    r_ih.font.size = Pt(14)
    r_ih.bold = True

    scalar_labels = (
        ("Dolzarblik", "dolzarblik"),
        ("Muammo", "muammo"),
        ("Maqsad", "maqsad"),
        ("Obyekt", "obyekt"),
        ("Predmet", "predmet"),
        ("Ilmiy yangilik", "ilmiy_yangilik"),
        ("Amaliy ahamiyat", "amaliy_ahamiyat"),
    )
    for label, key in scalar_labels:
        val = str(intro.get(key) or "").strip()
        if not val:
            continue
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.first_line_indent = Cm(1.25)
        r = p.add_run(f"{label}: {val}")
        r.font.name = "Times New Roman"
        r.font.size = Pt(14)

    for list_label, list_key in (("Vazifalar", "vazifalar"), ("Tadqiqot usullari", "usullar")):
        vals = intro.get(list_key)
        if isinstance(vals, list) and vals:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.line_spacing = 1.5
            p.paragraph_format.first_line_indent = Cm(1.25)
            r = p.add_run(f"{list_label}: " + "; ".join(str(x).strip() for x in vals if str(x).strip()))
            r.font.name = "Times New Roman"
            r.font.size = Pt(14)

    # Mundarija
    p_mh = doc.add_paragraph()
    p_mh.paragraph_format.line_spacing = 1.5
    p_mh.paragraph_format.space_before = Pt(10)
    r_mh = p_mh.add_run("Mundarija")
    r_mh.font.name = "Times New Roman"
    r_mh.font.size = Pt(14)
    r_mh.bold = True

    for idx, item in enumerate(outline.get("mundarija") or [], start=1):
        if not isinstance(item, dict):
            continue
        bolim_title = str(item.get("bolim") or f"{idx}-qism").strip()
        izoh = str(item.get("izoh") or "").strip()

        p_b = doc.add_paragraph()
        p_b.paragraph_format.line_spacing = 1.5
        p_b.paragraph_format.first_line_indent = Cm(1.25)
        r_b = p_b.add_run(f"{idx}. {bolim_title}" + (f" — {izoh}" if izoh else ""))
        r_b.font.name = "Times New Roman"
        r_b.font.size = Pt(14)
        r_b.bold = True

        paras = item.get("paragraflar")
        if isinstance(paras, list):
            for p_item in paras:
                if not isinstance(p_item, dict):
                    continue
                p_nomer = str(p_item.get("nomer") or "").strip()
                p_sarlavha = str(p_item.get("sarlavha") or "").strip()
                p_yoritiladi = str(p_item.get("yoritiladi") or "").strip()

                p_sub = doc.add_paragraph()
                p_sub.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p_sub.paragraph_format.line_spacing = 1.5
                p_sub.paragraph_format.left_indent = Cm(1.25)
                p_sub.paragraph_format.first_line_indent = Cm(1.25)
                r_sub = p_sub.add_run(
                    f"{p_nomer} {p_sarlavha}" + (f": {p_yoritiladi}" if p_yoritiladi else "")
                )
                r_sub.font.name = "Times New Roman"
                r_sub.font.size = Pt(14)

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return str(out_file)

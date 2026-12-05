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

logger = logging.getLogger("ai_slide_bot.extras.qa")

QA_TARGET_COUNT = 15
QA_PAGE_SIZE = 5
PLACEHOLDER_SOURCE = "[o'zingiz foydalangan manbani yozing]"

ALLOWED_QA_CATEGORIES: tuple[str, ...] = (
    "tanlov",
    "metodologiya",
    "manba",
    "tahlil",
    "xulosa",
    "amaliy",
    "tanqidiy",
)

MANDATORY_TOPICS: tuple[tuple[str, str, str], ...] = (
    (
        "tanlov",
        "Nega aynan shu mavzuni tanladingiz?",
        "Mavzuning dolzarbligi, amaliy ahamiyati va tadqiqot qiziqishini aniq va ishonchli asoslang.",
    ),
    (
        "xulosa",
        "Tadqiqot va tahlil bo'yicha asosiy xulosangiz nima?",
        "Eng muhim natijani qisqa, lo'nda va tahlilga tayangan holda ayting.",
    ),
    (
        "tahlil",
        "Muammoni keltirib chiqarayotgan eng katta sabab nima?",
        "Sababni tahlilda keltirilgan omillar bilan bog'lab ko'rsating.",
    ),
    (
        "amaliy",
        "Taklif etayotgan yechimingiz yoki taklifingizning ustunligi nimada?",
        "Ustunlikni mavjud yondashuvlar bilan solishtirgan holda aniq ko'rsating.",
    ),
    (
        "amaliy",
        "Taklifingizning amalda ishlash ehtimoli qanday va bunga nima kafolat beradi?",
        "Amaliy tatbiq shartlari va cheklovlarni real baholab javob bering.",
    ),
    (
        "manba",
        "Ushbu ishni tayyorlashda qaysi manbalarga tayandingiz?",
        "To'qima nom keltirmasdan manba turlarini ayting va [o'zingiz foydalangan manbani yozing] o'rin belgisini saqlang.",
    ),
)

SUPPLEMENTARY_QUESTIONS: tuple[tuple[str, str, str], ...] = (
    (
        "metodologiya",
        "Tahlil va xulosalarga kelishda qanday metodologiyadan foydalandingiz?",
        "Tahlil bosqichlari va mezonlarining mantiqiy izchilligini ko'rsating.",
    ),
    (
        "tanqidiy",
        "Tadqiqotingizdagi asosiy cheklovlar nimalardan iborat?",
        "Ma'lumot va uslubiy cheklovlarni ochiq, lekin xulosalarni ishonchli himoya qilib ayting.",
    ),
    (
        "tanqidiy",
        "Yechimingizga nisbatan bildirilishi mumkin bo'lgan eng kuchli tanqidiy e'tiroz qaysi?",
        "E'tirozni inkor etmasdan, uni yumshatish yo'lini ko'rsating.",
    ),
    (
        "amaliy",
        "Takliflar O'zbekiston sharoitiga qay darajada mos keladi?",
        "Mahalliy institutsional, iqtisodiy yoki amaliy sharoitga mosligini asoslang.",
    ),
    (
        "xulosa",
        "Ushbu mavzu va yechimning kelajakdagi rivojlanish istiqboli qanday?",
        "Keyingi bosqichlar va uzoq muddatli yo'nalishni aniq belgilang.",
    ),
    (
        "tahlil",
        "Tahlil jarayonida sizni eng ko'p o'ylantirgan ko'rsatkich yoki holat qaysi bo'ldi?",
        "Ko'rsatkichning mazmunini va uning qarorga ta'sirini tushuntiring.",
    ),
    (
        "metodologiya",
        "Tahlil natijalarining xolisligi va ishonchliligini qanday tekshirdingiz?",
        "Manbalar o'rtasidagi muvofiqlik va mantiqiy tekshiruvni qayd eting.",
    ),
    (
        "tanqidiy",
        "Agar resurslar cheklangan bo'lsa, birinchi navbatda qaysi vazifa bajarilishi kerak?",
        "Ustuvorlik ketma-ketligini natija-xarajat mantig'ida asoslang.",
    ),
    (
        "xulosa",
        "Himoya yakunida komissiya a'zolari yodda saqlashi kerak bo'lgan bitta asosiy fikr qaysi?",
        "Eng kuchli va esda qolarli yakuniy tezis bilan javob bering.",
    ),
)

QA_SYSTEM_EXTRA: str = (
    "Siz himoya komissiyasi a'zosisiz va bir vaqtning o'zida talabaning murabbiysisiz."
)

QA_USER_TEMPLATE: str = """MAVZU: {mavzu}  TAHLIL: {tahlil_json}  KONSEPSIYA: {konsepsiya_json}
Aynan 15 ta savol-javob tuzing. JSON: {"qa": [{"nomer": 1, "toifa": "tanlov | metodologiya | manba | tahlil | xulosa | amaliy | tanqidiy", "savol": "", "javob": "40-70 so'z, ishonchli va aniq", "maslahat": "javob berishda nimaga e'tibor berish (1 gap)"}]}
Majburiy savollar: nega aynan shu mavzuni tanladingiz; asosiy xulosangiz nima; eng katta sabab nima; taklifingizning ustunligi nimada; amalda ishlash ehtimoli qanday; qaysi manbalarga tayandingiz. Qolgan savollar: metodologiya, cheklovlar, tanqidiy e'tirozlar, O'zbekistonga moslik, kelajak. 'Qaysi manbalarga tayandingiz' javobida aniq kitob yoki hujjat nomini to'qimang: tayanilgan manba turlarini (rasmiy hujjatlar, xalqaro tashkilotlar hisobotlari, ilmiy maqolalar) ayting va '[o'zingiz foydalangan manbani yozing]' o'rin belgisini qoldiring. Javoblarda raqam faqat tahlildan."""


class QaGenerationError(Exception):
    """Komissiya savol-javoblarini yaratishda xatolik."""


def count_qa_words(text: str) -> int:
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
            temperature=0.45,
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
            "temperature": 0.45,
        },
    )
    response = model.generate_content(user_prompt)
    return getattr(response, "text", None) or ""


async def _request_qa_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise QaGenerationError("GEMINI_API_KEY topilmadi.")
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


def _normalize_category(raw_cat: Any) -> str:
    val = str(raw_cat or "tahlil").strip().lower()
    if val in ALLOWED_QA_CATEGORIES:
        return val
    if "manba" in val:
        return "manba"
    if "metod" in val:
        return "metodologiya"
    if "tanqid" in val or "cheklov" in val:
        return "tanqidiy"
    if "xulosa" in val:
        return "xulosa"
    if "tanlov" in val or "mavzu" in val:
        return "tanlov"
    return "amaliy"


def _sanitize_source_answer(answer: str) -> str:
    cleaned = " ".join((answer or "").strip().split())
    # Aniq kitob/hujjat qo'shtirnoqlarini olib tashlash
    cleaned = re.sub(r"[«»\"“”]", "", cleaned)
    if PLACEHOLDER_SOURCE.lower() not in cleaned.lower():
        if cleaned and not cleaned.endswith((".", "!", "?")):
            cleaned += "."
        cleaned = f"{cleaned} Jumladan, {PLACEHOLDER_SOURCE}.".strip()
    return cleaned


def _fit_answer_words(answer: str, min_words: int = 40, max_words: int = 70, is_source: bool = False) -> str:
    txt = " ".join((answer or "").strip().split())
    if is_source:
        txt = _sanitize_source_answer(txt)

    words = txt.split()
    if len(words) > max_words:
        if is_source and PLACEHOLDER_SOURCE.lower() in txt.lower():
            suffix = f" ({PLACEHOLDER_SOURCE})"
            keep = max(10, max_words - count_qa_words(suffix))
            txt = " ".join(words[:keep]).rstrip(",;:-") + suffix
        else:
            txt = " ".join(words[:max_words]).rstrip(",;:-") + "."

    words = txt.split()
    if len(words) < min_words:
        filler_phrases = [
            "Bu yondashuv tahlil natijalarining mantiqiy asosliligini mustahkamlaydi.",
            "Komissiya savollariga aniq dalillar bilan javob berishga yordam beradi.",
            "Amaliy va nazariy jihatlar o'rtasidagi bog'liqlikni ravshan ko'rsatadi.",
        ]
        for ph in filler_phrases:
            if count_qa_words(txt) >= min_words:
                break
            txt = f"{txt} {ph}".strip()

    return txt


def has_all_mandatory_questions(qa_list: list[dict[str, Any]]) -> bool:
    combined_q = " ".join(str(item.get("savol") or "").lower() for item in qa_list)
    checks = [
        ("mavzu" in combined_q and ("tanla" in combined_q or "nega" in combined_q)),
        ("xulosa" in combined_q),
        ("sabab" in combined_q),
        ("ustun" in combined_q),
        ("amal" in combined_q and ("ehtimol" in combined_q or "ishlash" in combined_q)),
        ("manba" in combined_q),
    ]
    return all(checks)


def _build_15_items(raw_items: Any, topic: str) -> list[dict[str, Any]]:
    incoming: list[dict[str, Any]] = []
    if isinstance(raw_items, list):
        for it in raw_items:
            if isinstance(it, dict):
                q_txt = " ".join(str(it.get("savol") or "").strip().split())
                a_txt = " ".join(str(it.get("javob") or "").strip().split())
                m_txt = " ".join(str(it.get("maslahat") or "").strip().split())
                cat = _normalize_category(it.get("toifa"))
                if q_txt and a_txt:
                    incoming.append(
                        {
                            "toifa": cat,
                            "savol": q_txt,
                            "javob": a_txt,
                            "maslahat": m_txt or "Savol mohiyatiga bevosita va ishonchli javob bering.",
                        }
                    )

    def _find_match(keywords: tuple[str, ...]) -> dict[str, Any] | None:
        for idx, item in enumerate(incoming):
            low_q = item["savol"].lower()
            if all(k in low_q for k in keywords):
                return incoming.pop(idx)
        return None

    mandatory_specs = [
        (
            ("mavzu", "tanla"),
            MANDATORY_TOPICS[0][0],
            MANDATORY_TOPICS[0][1],
            MANDATORY_TOPICS[0][2],
            False,
            f"«{topic}» mavzusi bugungi kunning eng muhim amaliy va ilmiy masalalaridan biri bo'lgani uchun tanlandi. Tadqiqot davomida mavjud jarayonlardagi bo'shliqlar aniqlanib, ularni bartaraf etishning asosli yo'llari o'rganildi. Bu mavzu nazariy bilim bilan amaliy yechimni uyg'unlashtirish imkonini beradi va tahliliy fikrlashni chuqur namoyon etadi.",
        ),
        (
            ("xulosa",),
            MANDATORY_TOPICS[1][0],
            MANDATORY_TOPICS[1][1],
            MANDATORY_TOPICS[1][2],
            False,
            f"«{topic}» bo'yicha olib borilgan tahlil shuni ko'rsatadiki, tizimli yondashuv va aniq mezonlarga tayangan yechimlar kutilgan samarani beradi. Tahlil natijalariga ko'ra muammoning ildizi kompleks omillarga bog'liq. Shu bois bosqichma-bosqich amalga oshiriladigan chora-tadbirlar natijadorlikni oshiradi va barqaror rivojlanishga xizmat qiladi.",
        ),
        (
            ("sabab",),
            MANDATORY_TOPICS[2][0],
            MANDATORY_TOPICS[2][1],
            MANDATORY_TOPICS[2][2],
            False,
            f"Tahlil natijalariga ko'ra, «{topic}» sohasidagi asosiy muammoning eng katta sababi jarayonlarning yetarli darajada muvofiqlashtirilmagani va tahliliy ma'lumotlarga asoslangan qarorlarning kamligidadir. Bu holat resurslardan foydalanish samaradorligini pasaytiradi. Sababni aniq belgilash yechimni maqsadli tanlashga imkon beradi.",
        ),
        (
            ("ustun",),
            MANDATORY_TOPICS[3][0],
            MANDATORY_TOPICS[3][1],
            MANDATORY_TOPICS[3][2],
            False,
            f"Taklif etilayotgan yechimning asosiy ustunligi uning amaliyligi, bosqichma-bosqich joriy etish mumkinligi va tahlilda aniqlangan real ehtiyojlarga yo'naltirilganligidadir. An'anaviy yondashuvlardan farqli o'laroq, taklif natijani nazorat qilish mexanizmlarini ham o'z ichiga oladi. Bu esa xarajatlarni maqbullashtirish va samarani tezroq ko'rish imkonini beradi.",
        ),
        (
            ("amal",),
            MANDATORY_TOPICS[4][0],
            MANDATORY_TOPICS[4][1],
            MANDATORY_TOPICS[4][2],
            False,
            f"Taklifning amalda ishlash ehtimoli yuqori, chunki u mavjud infratuzilma va bosqichma-bosqich tatbiq modeliga tayanadi. Albatta, kadrlar tayyorgarligi va ijro intizomi hal qiluvchi ahamiyatga ega. Agar tavsiyalar aniq mas'ullar va muddatlar bilan birga joriy etilsa, amaliy natija ishonchli bo'ladi.",
        ),
        (
            ("manba",),
            MANDATORY_TOPICS[5][0],
            MANDATORY_TOPICS[5][1],
            MANDATORY_TOPICS[5][2],
            True,
            f"Ishni tayyorlashda rasmiy me'yoriy-huquqiy hujjatlar, statistika va tahliliy hisobotlar hamda ilmiy maqolalardan foydalanildi. Tahliliy raqamlar faqat ishonchli manbalar asosida olindi. Jumladan, {PLACEHOLDER_SOURCE} manbalariga tayanilgan bo'lib, barcha ma'lumotlar mavzu mazmuniga muvofiq tartiblashtirildi.",
        ),
    ]

    selected_items: list[dict[str, Any]] = []
    for kw, cat, def_q, def_adv, is_src, def_a in mandatory_specs:
        found = _find_match(kw)
        q_final = found["savol"] if found else def_q
        a_raw = found["javob"] if found else def_a
        m_final = found["maslahat"] if found else def_adv
        a_final = _fit_answer_words(a_raw, min_words=40, max_words=70, is_source=is_src)
        selected_items.append(
            {
                "toifa": cat,
                "savol": q_final,
                "javob": a_final,
                "maslahat": m_final,
            }
        )

    for item in incoming:
        if len(selected_items) >= QA_TARGET_COUNT:
            break
        is_src = item["toifa"] == "manba" or "manba" in item["savol"].lower()
        selected_items.append(
            {
                "toifa": item["toifa"],
                "savol": item["savol"],
                "javob": _fit_answer_words(item["javob"], min_words=40, max_words=70, is_source=is_src),
                "maslahat": item["maslahat"],
            }
        )

    for cat, q_txt, adv_txt in SUPPLEMENTARY_QUESTIONS:
        if len(selected_items) >= QA_TARGET_COUNT:
            break
        def_ans = (
            f"«{topic}» mavzusi yuzasidan ushbu masala tahlil va konsepsiya bosqichlarida batafsil ko'rib chiqildi. "
            f"Asosiy e'tibor natijalarning asosliligi va amaliy tatbiq imkoniyatiga qaratildi. "
            f"Shu asosda yakuniy qarorlar izchil va xolis shakllantirildi."
        )
        selected_items.append(
            {
                "toifa": cat,
                "savol": q_txt,
                "javob": _fit_answer_words(def_ans, min_words=40, max_words=70, is_source=False),
                "maslahat": adv_txt,
            }
        )

    numbered: list[dict[str, Any]] = []
    for idx, it in enumerate(selected_items[:QA_TARGET_COUNT], start=1):
        numbered.append(
            {
                "nomer": idx,
                "toifa": it["toifa"],
                "savol": it["savol"],
                "javob": it["javob"],
                "maslahat": it["maslahat"],
            }
        )
    return numbered


async def generate_qa_session(
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    mavzu: str = "",
    daraja: str = "bakalavr",
    max_retries: int = 1,
) -> dict[str, Any]:
    """
    Komissiya berishi mumkin bo'lgan 15 ta savol va qisqa javoblar to'plamini yaratadi.
    15 ta ekanini va majburiy savollar borligini tekshiradi.
    """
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

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{QA_SYSTEM_EXTRA}"
    base_prompt = (
        QA_USER_TEMPLATE.replace("{mavzu}", topic)
        .replace("{tahlil_json}", json.dumps(analysis, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(concept, ensure_ascii=False, indent=2))
    )

    qa_items: list[dict[str, Any]] = []
    prompt_cur = base_prompt

    for attempt in range(max_retries + 1):
        parsed = await _request_qa_json(system_prompt, prompt_cur)
        cand = _build_15_items(parsed.get("qa"), topic)
        qa_items = cand
        if len(qa_items) == QA_TARGET_COUNT and has_all_mandatory_questions(qa_items):
            break
        if attempt < max_retries:
            prompt_cur = (
                f"{base_prompt}\n\nDIQQAT: Aynan 15 ta savol-javob bo'lsin va barcha 6 ta majburiy savol "
                f"(mavzu tanlovi, asosiy xulosa, eng katta sabab, taklif ustunligi, amalda ishlash ehtimoli, manbalar) "
                f"aniq kiritilsin."
            )

    if len(qa_items) != QA_TARGET_COUNT or not has_all_mandatory_questions(qa_items):
        raise QaGenerationError("15 ta savol-javob yoki majburiy savollar to'liq shakllanmadi.")

    return {
        "mavzu": topic,
        "jami_savollar": len(qa_items),
        "qa": qa_items,
    }


def filter_and_paginate_qa(
    qa_data: dict[str, Any],
    toifa: str | None = None,
    page: int = 0,
    page_size: int = QA_PAGE_SIZE,
) -> tuple[list[dict[str, Any]], int, int]:
    """
    Savol-javoblarni toifa bo'yicha filtrlaydi va sahifalaydi (standart 5 tadan).
    Qaytaradi: (sahifadagi_elementlar, joriy_sahifa, jami_sahifalar).
    """
    items = qa_data.get("qa") if isinstance(qa_data.get("qa"), list) else []
    cat_filter = (toifa or "").strip().lower()
    if cat_filter and cat_filter != "barchasi":
        filtered = [x for x in items if str(x.get("toifa") or "").lower() == cat_filter]
    else:
        filtered = list(items)

    size = max(1, int(page_size))
    total_pages = max(1, (len(filtered) + size - 1) // size)
    cur_page = max(0, min(int(page), total_pages - 1))
    start = cur_page * size
    end = start + size
    return filtered[start:end], cur_page, total_pages


def format_qa_page_text(
    qa_data: dict[str, Any],
    toifa: str | None = None,
    page: int = 0,
) -> tuple[str, int, int]:
    """Sahifadagi (5 tagacha) savol-javoblarni Telegram matni sifatida formatlaydi."""
    topic = str(qa_data.get("mavzu") or "Q&A").strip()
    page_items, cur_page, total_pages = filter_and_paginate_qa(qa_data, toifa=toifa, page=page, page_size=QA_PAGE_SIZE)
    cat_label = (toifa or "barchasi").upper()

    lines: list[str] = [
        f"❓ <b>Komissiya savol-javoblari (Q&A)</b> — <i>{topic}</i>",
        f"📂 Toifa: <b>{cat_label}</b> | 📄 Sahifa: <b>{cur_page + 1}/{total_pages}</b>",
        "",
    ]

    if not page_items:
        lines.append("Ushbu toifada hozircha savollar topilmadi.")
    else:
        for item in page_items:
            nomer = item.get("nomer", "")
            t_name = str(item.get("toifa") or "").upper()
            savol = str(item.get("savol") or "")
            javob = str(item.get("javob") or "")
            maslahat = str(item.get("maslahat") or "")
            lines.append(
                f"<b>{nomer}. [{t_name}] {savol}</b>\n"
                f"💬 <i>Javob:</i> {javob}\n"
                f"💡 <i>Maslahat:</i> {maslahat}\n"
            )

    return "\n".join(lines).strip(), cur_page, total_pages


def build_qa_docx(
    qa_data: dict[str, Any],
    output_path: str | Path = "komissiya_qa.docx",
) -> str:
    """15 ta savol-javobni .docx formatida saqlaydi."""
    doc = Document()
    for section in doc.sections:
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)

    topic = str(qa_data.get("mavzu") or "Komissiya savol-javoblari").strip()
    items = qa_data.get("qa") if isinstance(qa_data.get("qa"), list) else []

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(f"KOMISSIYA SAVOL-JAVOBLARI (Q&A) — {topic}")
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(15)
    r_title.bold = True

    for item in items:
        if not isinstance(item, dict):
            continue
        nomer = item.get("nomer", "")
        t_name = str(item.get("toifa") or "").upper()
        savol = str(item.get("savol") or "")
        javob = str(item.get("javob") or "")
        maslahat = str(item.get("maslahat") or "")

        p_q = doc.add_paragraph()
        r_q = p_q.add_run(f"{nomer}. [{t_name}] {savol}")
        r_q.font.name = "Times New Roman"
        r_q.font.size = Pt(12)
        r_q.bold = True

        p_a = doc.add_paragraph()
        r_a = p_a.add_run(f"Javob: {javob}")
        r_a.font.name = "Times New Roman"
        r_a.font.size = Pt(11)

        p_m = doc.add_paragraph()
        r_m = p_m.add_run(f"Maslahat: {maslahat}")
        r_m.font.name = "Times New Roman"
        r_m.font.size = Pt(11)
        r_m.italic = True

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return str(out_file)

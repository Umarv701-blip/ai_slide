from __future__ import annotations

import asyncio
import json
import logging
import math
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

logger = logging.getLogger("ai_slide_bot.extras.ideas")

IDEAS_TARGET_COUNT = 10
IDEAS_PAGE_SIZE = 5

IDEAS_SYSTEM_EXTRA: str = (
    "Siz innovatsiya konsultantisiz. Umumiy gaplardan ('texnologiyani rivojlantirish', "
    "'AI dan foydalanish') qoching: har g'oya aniq mexanizmga ega bo'lsin."
)

IDEAS_USER_TEMPLATE: str = """MAVZU: {mavzu}  TAHLIL: {tahlil_json}  KONSEPSIYA: {konsepsiya_json}
10 ta innovatsion g'oya bering. JSON:
{"goyalar": [{"nomer": 1, "nomi": "", "qanday_ishlaydi": "2-3 gap, aniq mexanizm", "kimga_foydali": "aniq auditoriya", "afzalligi": "mavjud yechimdan farqi", "murakkablik": "past | orta | yuqori", "kerakli_resurs": "qisqa"}]}
Qoidalar: g'oyalar bir-birini takrorlamasin; kamida 4 tasi kichik resurs bilan O'zbekiston sharoitida amalga oshirilishi mumkin bo'lsin; kamida 2 tasi texnologik, kamida 2 tasi tashkiliy/siyosiy yechim bo'lsin; har g'oya tahlildagi muammo yoki sababga bog'lansin."""


class IdeasGenerationError(Exception):
    """Innovatsion g'oyalar yaratishda yuzaga keladigan xatolik."""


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


async def _request_ideas_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise IdeasGenerationError("GEMINI_API_KEY topilmadi.")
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


def _canonical_name_key(name: str) -> str:
    norm = re.sub(r"[^\w\s]+", " ", (name or "").lower(), flags=re.UNICODE)
    return " ".join(norm.split())


def _normalize_complexity(raw_val: Any) -> str:
    val = str(raw_val or "").strip().lower()
    val = val.replace("o'rta", "orta").replace("o‘rta", "orta").replace("oʻrta", "orta")
    if val in ("past", "low", "oson", "kichik"):
        return "past"
    if val in ("yuqori", "high", "murakkab", "katta"):
        return "yuqori"
    return "orta"


def _build_fallback_ideas(topic: str) -> list[dict[str, Any]]:
    templates = [
        (
            "Hududiy pilot-reyting kartasi",
            f"«{topic}» bo'yicha 3 ta tumanda 60 kunlik tajriba o'tkazilib, natijalar ochiq reyting jadvaliga kiritiladi. "
            f"Eng yuqori ko'rsatkichga erishgan jamoalarga qo'shimcha metodik va tashkiliy ko'mak ajratiladi.",
            "Mahalliy ijro organlari va soha koordinatorlari",
            "An'anaviy umumiy hisobot o'rniga natijaga bog'langan qisqa siklli sinov qo'llaniladi.",
            "past",
            "Minimal byudjet, ishchi guruh vaqti va elektron jadval",
        ),
        (
            "Avtomatik po'st-chek va xato signallari moduli",
            f"«{topic}» jarayonidagi har bir bosqich yakunida majburiy nazorat punktlari o'rnatiladi va shablon og'ishlari "
            f"avtomatik ogohlantirish sifatida mas'ulga yuboriladi. Shu yo'l bilan xatolar yakuniy bosqichga o'tmasdan aniqlanadi.",
            "Jarayon ijrochilari va sifat nazoratchilari",
            "Xatolarni ish yakunida emas, jarayon ichida tezkor bloklash mexanizmi ishlaydi.",
            "past",
            "Mavjud ishchi vositalar va 1-2 haftalik sozlash ishi",
        ),
        (
            "Ikki tomonlama «Mentorga-biriktirish» (Peer-Pair) dasturi",
            f"«{topic}» bo'yicha tajribali amaliyotchi va yangi ishtirokchi haftalik aniq topshiriq ustida juftlikda ishlaydi. "
            f"Har 2 haftada natija amaliy keys orqali tekshirilib, keyingi vazifa belgilanadi.",
            "Yangi mutaxassislar, talabalar va kichik jamoalar",
            "Nazariy ma'ruza o'rniga bevosita amaliy vazifa ustida juftlik mentorligi yo'lga qo'yiladi.",
            "past",
            "Kichik resurs: mentorlar jadvali va nazorat ro'yxati",
        ),
        (
            "Standartlashtirilgan «1 sahifalik qaror kartasi» reglamenti",
            f"«{topic}» yuzasidan har bir taklif kiritilishidan oldin muammo sababi, muqobil variant va xavf ko'rsatilgan "
            f"1 sahifalik kartada rasmiylashtiriladi. Kartasiz kiritilgan tashabbus muhokamaga chiqarilmaydi.",
            "Qaror qabul qiluvchi rahbarlar va loyiha guruhlari",
            "Uzun va noaniq tushuntirish xatlari o'rniga taqqoslanadigan qaror formati joriy etiladi.",
            "past",
            "Qog'oz/elektron shablon va ichki tartib-qoida",
        ),
        (
            "Ochiq savol-javob va xatolar bazasi (FAQ-Ledger)",
            f"«{topic}» amaliyotida eng ko'p uchraydigan savollar, rad etish sabablari va tayyor yechim namunalari "
            f"yagona qidiruvli bazaga jamlanadi. Har yangi holat qo'shilganda eski javob yangilanadi.",
            "Foydalanuvchilar, murojaatchilar va yangi xodimlar",
            "Bir xil savolga qayta-qayta qo'lda javob berish o'rniga tasdiqlangan javoblar markazlashtiriladi.",
            "past",
            "Oddiy bilimlar bazasi va haftalik yangilash mas'uli",
        ),
        (
            "Bosqichma-bosqich resurs ajratish (Milestone Gate) tizimi",
            f"«{topic}» loyihasida mablag' va vakolatlar bir yo'la emas, har bir bosqich KPI tasdiqlangach "
            f"navbatdagi transh shaklida ochiladi. Ko'rsatkich bajarilmasa, sabab tahlil qilinib tuzatish kiritiladi.",
            "Loyiha homiylari, byudjet taqsimlovchilar va rahbarlar",
            "Oldindan to'liq ajratilgan resursning samarasiz sarflanish xavfini kamaytiradi.",
            "orta",
            "Moliyaviy-nazorat jadvali va bosqichma-bosqich tasdiq tartibi",
        ),
        (
            "Hududiy ehtiyojlar xaritasi va marshrut generatori",
            f"«{topic}» bo'yicha hududlardagi real ehtiyoj ko'rsatkichlari yagona xaritada jamlanib, xizmat yoki "
            f"resurs yetkazish marshruti yuklamaga qarab avtomatik taqsimlanadi. Kam yuklangan yo'nalishlar bo'sh vaqtda qo'shib yuriladi.",
            "Logistika, xizmat ko'rsatish va hududiy boshqaruv guruhlari",
            "Oddiy geografik yaqinlikka emas, real talab va vaqt oynasiga asoslangan marshrut tuziladi.",
            "orta",
            "Hududiy ma'lumotlar to'plami va xaritalash/taqsimot moduli",
        ),
        (
            "Ssenariyli simulyatsiya va stress-test moduli",
            f"«{topic}» qoidasi yoki modeli joriy etilishidan oldin keskin o'zgarish (narx, talab yoki yuklama sakrashi) "
            f"ssenariylarida sinovdan o'tkaziladi. Zaif nuqtalar real ishga tushishidan avval aniqlanadi.",
            "Tahlilchilar, siyosat ishlab chiquvchilar va risk menejerlari",
            "Reaktsion tuzatish o'rniga o'zgarishlar ta'sirini oldindan modellashtirish imkonini beradi.",
            "orta",
            "Hisob-kitob modeli, test ssenariylari va tahlilchi vaqti",
        ),
        (
            "Moslashuvchan ko'rsatkichlar va erta signal paneli",
            f"«{topic}» jarayonidagi asosiy ko'rsatkichlar belgilangan chegaraga yaqinlashganda tizim ogohlantirish "
            f"beradi va tavsiya etiladigan tuzatuvchi amallar ro'yxatini ko'rsatadi. Bu rahbarlarga muammo chuqurlashmasdan aralashish imkonini beradi.",
            "Operatsion rahbarlar va monitoring bo'linmalari",
            "Oy yakunidagi kechikkan hisobot o'rniga real vaqtga yaqin ogohlantirish mexanizmi ishlaydi.",
            "yuqori",
            "Ma'lumotlar manbalari integratsiyasi va monitoring paneli",
        ),
        (
            "Ko'p tomonlama kelishuv va shaffof kuzatuv reyestri",
            f"«{topic}» bilan bog'liq majburiyatlar, muddatlar va ijro holati barcha ishtirokchilar ko'ra oladigan "
            f"yagona reyestrda qayd etiladi. Har bir o'zgarish va mas'ul shaxs tarixi saqlanib boriladi.",
            "Hamkor tashkilotlar, ijrochilar va nazorat qiluvchi tomonlar",
            "Alohida yozishmalar va tarqoq jadvallar o'rniga yagona javobgarlik izini ta'minlaydi.",
            "yuqori",
            "Markazlashgan reyestr tizimi va kirish huquqlari reglamenti",
        ),
    ]

    result: list[dict[str, Any]] = []
    for idx, (nomi, mex, aud, farq, mur, res) in enumerate(templates, start=1):
        result.append(
            {
                "nomer": idx,
                "nomi": nomi,
                "qanday_ishlaydi": mex,
                "kimga_foydali": aud,
                "afzalligi": farq,
                "murakkablik": mur,
                "kerakli_resurs": res,
            }
        )
    return result


def _normalize_ideas_list(raw_ideas: Any, topic: str) -> list[dict[str, Any]]:
    seen_names: set[str] = set()
    normalized: list[dict[str, Any]] = []

    if isinstance(raw_ideas, list):
        for raw in raw_ideas:
            if not isinstance(raw, dict):
                continue
            nomi = " ".join(str(raw.get("nomi") or "").strip().split())
            if not nomi:
                continue
            name_key = _canonical_name_key(nomi)
            if not name_key or name_key in seen_names:
                continue
            seen_names.add(name_key)

            qanday_ishlaydi = " ".join(str(raw.get("qanday_ishlaydi") or "").strip().split())
            kimga_foydali = " ".join(str(raw.get("kimga_foydali") or "").strip().split())
            afzalligi = " ".join(str(raw.get("afzalligi") or "").strip().split())
            murakkablik = _normalize_complexity(raw.get("murakkablik"))
            kerakli_resurs = " ".join(str(raw.get("kerakli_resurs") or "").strip().split())

            if not qanday_ishlaydi:
                qanday_ishlaydi = (
                    f"«{topic}» bo'yicha {nomi.lower()} mexanizmi aniq bosqich va mas'ullar "
                    f"taqsimoti asosida amaliyotga joriy etiladi."
                )
            if not kimga_foydali:
                kimga_foydali = f"«{topic}» sohasidagi mutaxassislar, ijrochilar va foydalanuvchilar"
            if not afzalligi:
                afzalligi = "An'anaviy yondashuvlarga nisbatan tezkor va o'lchanadigan natija beradi."
            if not kerakli_resurs:
                kerakli_resurs = "Minimal tashkiliy va texnik resurs"

            normalized.append(
                {
                    "nomer": len(normalized) + 1,
                    "nomi": nomi,
                    "qanday_ishlaydi": qanday_ishlaydi,
                    "kimga_foydali": kimga_foydali,
                    "afzalligi": afzalligi,
                    "murakkablik": murakkablik,
                    "kerakli_resurs": kerakli_resurs,
                }
            )
            if len(normalized) >= IDEAS_TARGET_COUNT:
                break

    if len(normalized) < IDEAS_TARGET_COUNT:
        for fb in _build_fallback_ideas(topic):
            if len(normalized) >= IDEAS_TARGET_COUNT:
                break
            fb_key = _canonical_name_key(fb["nomi"])
            if fb_key in seen_names:
                continue
            seen_names.add(fb_key)
            item = dict(fb)
            item["nomer"] = len(normalized) + 1
            normalized.append(item)

    for idx, item in enumerate(normalized[:IDEAS_TARGET_COUNT], start=1):
        item["nomer"] = idx

    return normalized[:IDEAS_TARGET_COUNT]


async def generate_innovative_ideas(
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    mavzu: str = "",
    daraja: str = "bakalavr",
    max_retries: int = 1,
) -> dict[str, Any]:
    """10 ta takrorlanmas innovatsion g'oyani yaratadi."""
    level = _normalize_daraja(daraja)
    analysis = tahlil_json if isinstance(tahlil_json, dict) else {}
    concept = konsepsiya_json if isinstance(konsepsiya_json, dict) else {}
    topic = " ".join((mavzu or analysis.get("mavzu") or "Tanlangan mavzu").strip().split())

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{IDEAS_SYSTEM_EXTRA}"
    base_prompt = (
        IDEAS_USER_TEMPLATE.replace("{mavzu}", topic)
        .replace("{tahlil_json}", json.dumps(analysis, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(concept, ensure_ascii=False, indent=2))
    )

    ideas_list: list[dict[str, Any]] = []
    prompt_cur = base_prompt

    for attempt in range(max_retries + 1):
        parsed = await _request_ideas_json(system_prompt, prompt_cur)
        ideas_list = _normalize_ideas_list(parsed.get("goyalar"), topic=topic)
        if len(ideas_list) == IDEAS_TARGET_COUNT:
            break
        if attempt < max_retries:
            prompt_cur = (
                f"{base_prompt}\n\nDIQQAT: Aynan {IDEAS_TARGET_COUNT} ta, nomlari bir-birini "
                f"takrorlamaydigan aniq g'oya bering."
            )

    if len(ideas_list) != IDEAS_TARGET_COUNT:
        raise IdeasGenerationError(
            f"10 ta innovatsion g'oya shakllanmadi ({len(ideas_list)} ta)."
        )

    return {
        "mavzu": topic,
        "daraja": level,
        "jami_goyalar": len(ideas_list),
        "goyalar": ideas_list,
    }


def format_ideas_page_text(
    ideas_data: dict[str, Any],
    page: int = 0,
    page_size: int = IDEAS_PAGE_SIZE,
) -> tuple[str, int, int]:
    """G'oyalarni 5 tadan sahifalab matn ko'rinishida qaytaradi: (matn, joriy_sahifa, jami_sahifa)."""
    topic = str(ideas_data.get("mavzu") or "Innovatsion g'oyalar").strip()
    items = ideas_data.get("goyalar") if isinstance(ideas_data.get("goyalar"), list) else []
    total_items = len(items)
    size = max(1, int(page_size))
    total_pages = max(1, math.ceil(total_items / size))
    cur_page = max(0, min(int(page), total_pages - 1))

    start_idx = cur_page * size
    end_idx = start_idx + size
    page_items = items[start_idx:end_idx]

    lines: list[str] = [
        f"💡 <b>Innovatsion g'oyalar:</b> {topic}",
        f"Sahifa: <b>{cur_page + 1}/{total_pages}</b> ({start_idx + 1}–{min(end_idx, total_items)} / {total_items})",
        "",
    ]

    for g in page_items:
        if not isinstance(g, dict):
            continue
        nomer = g.get("nomer", "")
        nomi = str(g.get("nomi") or "").strip()
        mex = str(g.get("qanday_ishlaydi") or "").strip()
        aud = str(g.get("kimga_foydali") or "").strip()
        farq = str(g.get("afzalligi") or "").strip()
        mur = str(g.get("murakkablik") or "orta").strip()
        mur_label = "o'rta" if mur == "orta" else mur
        res = str(g.get("kerakli_resurs") or "").strip()

        lines.append(
            f"<b>{nomer}. {nomi}</b> <i>[{mur_label}]</i>\n"
            f"• <b>Mexanizm:</b> {mex}\n"
            f"• <b>Auditoriya:</b> {aud}\n"
            f"• <b>Farqi:</b> {farq}\n"
            f"• <b>Resurs:</b> {res}"
        )
        lines.append("")

    return "\n".join(lines).strip(), cur_page, total_pages


def build_ideas_docx(
    ideas_data: dict[str, Any],
    output_path: str | Path = "innovatsion_goyalar.docx",
) -> str:
    """10 ta innovatsion g'oyani .docx hujjat ko'rinishida saqlaydi."""
    doc = Document()
    for section in doc.sections:
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)

    topic = str(ideas_data.get("mavzu") or "Innovatsion g'oyalar").strip()
    items = ideas_data.get("goyalar") if isinstance(ideas_data.get("goyalar"), list) else []

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(f"INNOVATSION G'OYALAR — {topic}")
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(15)
    r_title.bold = True

    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_meta = p_meta.add_run(f"Jami g'oyalar: {len(items)} ta")
    r_meta.font.name = "Times New Roman"
    r_meta.font.size = Pt(11)

    for g in items:
        if not isinstance(g, dict):
            continue
        nomer = g.get("nomer", "")
        nomi = str(g.get("nomi") or "").strip()
        mur = str(g.get("murakkablik") or "orta").strip()
        mur_label = "o'rta" if mur == "orta" else mur

        p_hdr = doc.add_paragraph()
        r_hdr = p_hdr.add_run(f"{nomer}. {nomi} (Murakkablik: {mur_label})")
        r_hdr.font.name = "Times New Roman"
        r_hdr.font.size = Pt(12)
        r_hdr.bold = True

        for lbl, key in (
            ("Qanday ishlaydi", "qanday_ishlaydi"),
            ("Kimga foydali", "kimga_foydali"),
            ("Afzalligi", "afzalligi"),
            ("Kerakli resurs", "kerakli_resurs"),
        ):
            p_b = doc.add_paragraph()
            r_b = p_b.add_run(f"{lbl}: {g.get(key, '')}")
            r_b.font.name = "Times New Roman"
            r_b.font.size = Pt(11)

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return str(out_file)

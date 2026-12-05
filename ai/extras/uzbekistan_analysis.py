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

logger = logging.getLogger("ai_slide_bot.extras.uzbekistan_analysis")

UZ_MIN_ITEMS = 4
UZ_MAX_ITEMS = 5
UZ_VERIFY_REMINDER = "Huquqiy hujjatlarni lex.uz saytida, statistikani stat.uz saytida tekshiring"

UZBEKISTAN_ANALYSIS_SYSTEM_EXTRA: str = (
    "Siz O'zbekiston sharoitini yaxshi biladigan tahlilchisiz. Qonun, farmon, qaror va "
    "dastur nomlarini faqat aniq bilsangiz yozing; raqam va sanani to'qimang."
)

UZBEKISTAN_ANALYSIS_USER_TEMPLATE: str = """MAVZU: {mavzu}  TAHLIL: {tahlil_json}  KONSEPSIYA: {konsepsiya_json}
JSON:
{"mavjud_holat": "4-5 gap",
 "muammolar": [{"muammo": "", "izoh": "1-2 gap"}],
 "davlat_siyosati": "3-4 gap, aniq bilgan strategiya/dasturlar",
 "huquqiy_asoslar": [{"hujjat": "nomi", "mohiyati": "1 gap", "tekshirish_kerak": true}],
 "imkoniyatlar": ["3-4 ta"],
 "tasir": {"aholiga": "2-3 gap", "biznesga": "2-3 gap"},
 "istiqbollar": ["3-4 ta"],
 "amaliy_takliflar": [{"taklif": "", "kim_amalga_oshiradi": "", "kutilgan_natija": ""}]}
'muammolar' 4-5 ta, 'amaliy_takliflar' 4-5 ta bo'lsin. Huquqiy hujjatning raqami yoki sanasini aniq bilmasangiz, faqat mazmunini yozing."""


class UzbekistanAnalysisError(Exception):
    """O'zbekiston tahlilini yaratishda xatolik."""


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


async def _request_uz_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise UzbekistanAnalysisError("GEMINI_API_KEY topilmadi.")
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


def _strip_doc_numbers_and_dates(doc_name: str) -> str:
    cleaned = " ".join((doc_name or "").strip().split())
    # Agar hujjat raqami yoki sanasi noaniq shaklda yozilgan bo'lsa, uni yumshoq tozalaymiz
    cleaned = re.sub(r"\b(?:PQ|PF|O'RQ|RQ)-\d+\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b\d{2}\.\d{2}\.\d{4}\b", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,;-")
    return cleaned or "Sohani tartibga soluvchi normativ-huquqiy hujjat"


def _normalize_uz_analysis(raw: dict[str, Any], topic: str, tahlil_json: dict[str, Any]) -> dict[str, Any]:
    uz_seed = tahlil_json.get("ozbekiston") if isinstance(tahlil_json.get("ozbekiston"), dict) else {}

    mavjud_holat = " ".join(
        str(raw.get("mavjud_holat") or uz_seed.get("holat") or "").strip().split()
    )
    if not mavjud_holat:
        mavjud_holat = (
            f"O'zbekistonda «{topic}» yo'nalishida institutsional va raqamli islohotlar bosqichma-bosqich "
            f"amalga oshirilmoqda. Hududiy xususiyatlar va resurs salohiyati soha rivojida muhim o'rin tutadi. "
            f"Shu bilan birga, amaliy jarayonlarni zamonaviy talablarga moslashtirish davom etmoqda."
        )

    raw_problems = raw.get("muammolar") if isinstance(raw.get("muammolar"), list) else []
    muammolar: list[dict[str, str]] = []
    for p in raw_problems:
        if not isinstance(p, dict):
            continue
        m_txt = " ".join(str(p.get("muammo") or "").strip().split())
        i_txt = " ".join(str(p.get("izoh") or "").strip().split())
        if m_txt:
            muammolar.append(
                {
                    "muammo": m_txt,
                    "izoh": i_txt or "Ushbu muammo sohadagi jarayonlar samaradorligiga bevosita ta'sir ko'rsatadi.",
                }
            )
        if len(muammolar) >= UZ_MAX_ITEMS:
            break

    default_problems = [
        ("Hududiy tafovutlar", "Viloyat va tumanlar kesimida infratuzilma hamda tayyorgarlik darajasi bir xil emas."),
        ("Jarayonlarni raqamlashtirish", "Ayrim xizmat va hisobot jarayonlarida qo'lda bajariladigan amallar ulushi saqlanib qolmoqda."),
        ("Kadrlar salohiyati", "Sohada zamonaviy amaliy ko'nikmalarga ega mutaxassislarni jalb etish va malakasini oshirish zarur."),
        ("Idoralararo muvofiqlik", "Mas'ul tuzilmalar o'rtasida ma'lumot almashinuvi va ijro nazoratini kuchaytirish talab etiladi."),
    ]
    for dp_title, dp_desc in default_problems:
        if len(muammolar) >= UZ_MIN_ITEMS:
            break
        muammolar.append({"muammo": dp_title, "izoh": dp_desc})

    davlat_siyosati = " ".join(
        str(raw.get("davlat_siyosati") or uz_seed.get("siyosat") or "").strip().split()
    )
    if not davlat_siyosati:
        davlat_siyosati = (
            f"O'zbekistonda «{topic}» bilan bog'liq yo'nalishlar davlat strategiyalari va ijtimoiy-iqtisodiy "
            f"dasturlar doirasida qo'llab-quvvatlanmoqda. Asosiy e'tibor ochiqlik, raqamlashtirish va "
            f"amaliy natijadorlikka qaratilgan."
        )

    raw_laws = raw.get("huquqiy_asoslar") if isinstance(raw.get("huquqiy_asoslar"), list) else []
    huquqiy_asoslar: list[dict[str, Any]] = []
    for item in raw_laws:
        if not isinstance(item, dict):
            continue
        raw_doc = str(item.get("hujjat") or "").strip()
        if not raw_doc:
            continue
        hujjat_name = _strip_doc_numbers_and_dates(raw_doc)
        mohiyati = " ".join(str(item.get("mohiyati") or "").strip().split()) or (
            "Sohadagi munosabatlar va vakolatlarni tartibga solishga qaratilgan normativ yo'nalish."
        )
        verify_flag = bool(item.get("tekshirish_kerak")) if isinstance(item.get("tekshirish_kerak"), bool) else True
        huquqiy_asoslar.append(
            {
                "hujjat": hujjat_name,
                "mohiyati": mohiyati,
                "tekshirish_kerak": verify_flag,
            }
        )

    if not huquqiy_asoslar:
        huquqiy_asoslar.append(
            {
                "hujjat": "Sohani tartibga soluvchi qonunchilik va davlat dasturlari",
                "mohiyati": "Tegishli sohada huquqiy tartibot, kafolatlar va nazorat mexanizmlarini belgilaydi.",
                "tekshirish_kerak": True,
            }
        )

    raw_opps = raw.get("imkoniyatlar") if isinstance(raw.get("imkoniyatlar"), list) else []
    imkoniyatlar = [" ".join(str(x or "").strip().split()) for x in raw_opps if str(x or "").strip()][:4]
    while len(imkoniyatlar) < 3:
        imkoniyatlar.append(f"«{topic}» yo'nalishida yangi tashabbus va loyihalarni yo'lga qo'yish imkoniyati.")

    raw_impact = raw.get("tasir") if isinstance(raw.get("tasir"), dict) else {}
    aholiga = " ".join(str(raw_impact.get("aholiga") or "").strip().split()) or (
        "Aholi uchun xizmatlardan foydalanish qulayligi ortadi va amaliy natijalar yaqqol seziladi."
    )
    biznesga = " ".join(str(raw_impact.get("biznesga") or "").strip().split()) or (
        "Tadbirkorlik subyektlari uchun shaffof muhit, yangi bozor va hamkorlik imkoniyatlari yaratiladi."
    )

    raw_prospects = raw.get("istiqbollar") if isinstance(raw.get("istiqbollar"), list) else []
    istiqbollar = [" ".join(str(x or "").strip().split()) for x in raw_prospects if str(x or "").strip()][:4]
    while len(istiqbollar) < 3:
        istiqbollar.append(f"Uzoq muddatda «{topic}» bo'yicha barqaror va tizimli rivojlanishga erishish.")

    raw_proposals = raw.get("amaliy_takliflar") if isinstance(raw.get("amaliy_takliflar"), list) else []
    amaliy_takliflar: list[dict[str, str]] = []
    for pr in raw_proposals:
        if not isinstance(pr, dict):
            continue
        t_txt = " ".join(str(pr.get("taklif") or "").strip().split())
        who_txt = " ".join(str(pr.get("kim_amalga_oshiradi") or "").strip().split())
        res_txt = " ".join(str(pr.get("kutilgan_natija") or "").strip().split())
        if t_txt:
            amaliy_takliflar.append(
                {
                    "taklif": t_txt,
                    "kim_amalga_oshiradi": who_txt or "Mas'ul vazirlik, idora va mahalliy tuzilmalar",
                    "kutilgan_natija": res_txt or "Jarayon samaradorligi va xizmat sifati yaxshilanadi.",
                }
            )
        if len(amaliy_takliflar) >= UZ_MAX_ITEMS:
            break

    default_proposals = [
        (
            "Raqamli monitoring va ochiq hisobot tizimini joriy etish",
            "Tegishli vazirlik va idoralar",
            "Ijro shaffofligi oshadi va kechikishlar kamayadi.",
        ),
        (
            "Hududiy tajriba-sinov loyihalarini bosqichma-bosqich kengaytirish",
            "Viloyat va tuman hokimliklari hamda soha mutasaddilari",
            "Eng samarali yechimlar boshqa hududlarga ham moslashtiriladi.",
        ),
        (
            "Mutaxassislar va xodimlar malakasini amaliy dasturlar asosida oshirish",
            "Oliy ta'lim muassasalari va malaka oshirish markazlari",
            "Kadrlarning amaliy kompetensiyasi mustahkamlanadi.",
        ),
        (
            "Davlat-xususiy sheriklik asosida qo'shma tashabbuslarni rag'batlantirish",
            "Davlat organlari va xususiy sektor vakillari",
            "Qo'shimcha investitsiya va innovatsion yechimlar jalb etiladi.",
        ),
    ]
    for dp_t, dp_w, dp_r in default_proposals:
        if len(amaliy_takliflar) >= UZ_MIN_ITEMS:
            break
        amaliy_takliflar.append(
            {
                "taklif": dp_t,
                "kim_amalga_oshiradi": dp_w,
                "kutilgan_natija": dp_r,
            }
        )

    return {
        "mavzu": topic,
        "mavjud_holat": mavjud_holat,
        "muammolar": muammolar,
        "davlat_siyosati": davlat_siyosati,
        "huquqiy_asoslar": huquqiy_asoslar,
        "imkoniyatlar": imkoniyatlar,
        "tasir": {
            "aholiga": aholiga,
            "biznesga": biznesga,
        },
        "istiqbollar": istiqbollar,
        "amaliy_takliflar": amaliy_takliflar,
        "eslatma": UZ_VERIFY_REMINDER,
    }


async def generate_uzbekistan_analysis(
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    daraja: str = "bakalavr",
    mavzu: str = "",
) -> dict[str, Any]:
    """Mavzu bo'yicha O'zbekiston tahlilini (7 bo'lim + eslatma) yaratadi."""
    level = _normalize_daraja(daraja)
    analysis = tahlil_json if isinstance(tahlil_json, dict) else {}
    concept = konsepsiya_json if isinstance(konsepsiya_json, dict) else {}
    topic = " ".join((mavzu or analysis.get("mavzu") or "Tanlangan mavzu").strip().split())

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{UZBEKISTAN_ANALYSIS_SYSTEM_EXTRA}"
    user_prompt = (
        UZBEKISTAN_ANALYSIS_USER_TEMPLATE.replace("{mavzu}", topic)
        .replace("{tahlil_json}", json.dumps(analysis, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(concept, ensure_ascii=False, indent=2))
    )

    parsed = await _request_uz_json(system_prompt, user_prompt)
    return _normalize_uz_analysis(parsed, topic=topic, tahlil_json=analysis)


def format_uzbekistan_analysis_blocks(uz_data: dict[str, Any]) -> list[str]:
    """O'zbekiston tahlilining 7 bo'limini va doimiy eslatmani Telegram bloklariga ajratadi."""
    topic = str(uz_data.get("mavzu") or "O'zbekiston tahlili").strip()
    reminder = str(uz_data.get("eslatma") or UZ_VERIFY_REMINDER).strip()

    # 1. Mavjud holat
    b1 = f"🇺🇿 <b>O'zbekiston tahlili:</b> {topic}\n\n<b>1. Mavjud holat</b>\n{uz_data.get('mavjud_holat', '')}"

    # 2. Muammolar
    probs = uz_data.get("muammolar") if isinstance(uz_data.get("muammolar"), list) else []
    p_lines = [f"• <b>{p.get('muammo', '')}:</b> {p.get('izoh', '')}" for p in probs if isinstance(p, dict)]
    b2 = "<b>2. Muammolar</b>\n" + "\n".join(p_lines)

    # 3. Davlat siyosati va huquqiy asoslar
    laws = uz_data.get("huquqiy_asoslar") if isinstance(uz_data.get("huquqiy_asoslar"), list) else []
    law_lines: list[str] = []
    for lw in laws:
        if not isinstance(lw, dict):
            continue
        flag = " 🔎 tekshiring" if lw.get("tekshirish_kerak") is True else ""
        law_lines.append(f"• <b>{lw.get('hujjat', '')}</b>{flag} — {lw.get('mohiyati', '')}")
    b3 = (
        "<b>3. Davlat siyosati va huquqiy asoslar</b>\n"
        f"{uz_data.get('davlat_siyosati', '')}\n"
        + ("\n".join(law_lines) if law_lines else "")
    ).strip()

    # 4. Imkoniyatlar
    opps = uz_data.get("imkoniyatlar") if isinstance(uz_data.get("imkoniyatlar"), list) else []
    b4 = "<b>4. Imkoniyatlar</b>\n" + "\n".join(f"• {x}" for x in opps)

    # 5. Aholi va biznesga ta'sir
    impact = uz_data.get("tasir") if isinstance(uz_data.get("tasir"), dict) else {}
    b5 = (
        "<b>5. Ta'sir (aholiga va biznesga)</b>\n"
        f"• <b>Aholiga:</b> {impact.get('aholiga', '')}\n"
        f"• <b>Biznesga:</b> {impact.get('biznesga', '')}"
    )

    # 6. Istiqbollar
    pros = uz_data.get("istiqbollar") if isinstance(uz_data.get("istiqbollar"), list) else []
    b6 = "<b>6. Istiqbollar</b>\n" + "\n".join(f"• {x}" for x in pros)

    # 7. Amaliy takliflar + doimiy eslatma
    props = uz_data.get("amaliy_takliflar") if isinstance(uz_data.get("amaliy_takliflar"), list) else []
    pr_lines: list[str] = []
    for idx, pr in enumerate(props, start=1):
        if not isinstance(pr, dict):
            continue
        pr_lines.append(
            f"{idx}. <b>{pr.get('taklif', '')}</b>\n"
            f"   <i>Mas'ul:</i> {pr.get('kim_amalga_oshiradi', '')} | <i>Natija:</i> {pr.get('kutilgan_natija', '')}"
        )
    b7 = (
        "<b>7. Amaliy takliflar</b>\n"
        + "\n".join(pr_lines)
        + f"\n\n📌 <i>{reminder}.</i>"
    )

    return [b1, b2, b3, b4, b5, b6, b7]


def build_uzbekistan_analysis_docx(
    uz_data: dict[str, Any],
    output_path: str | Path = "ozbekiston_tahlili.docx",
) -> str:
    """O'zbekiston tahlilini .docx formatida saqlaydi."""
    doc = Document()
    for section in doc.sections:
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)

    topic = str(uz_data.get("mavzu") or "O'zbekiston tahlili").strip()
    reminder = str(uz_data.get("eslatma") or UZ_VERIFY_REMINDER).strip()

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(f"O'ZBEKISTON TAHLILI — {topic}")
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(15)
    r_title.bold = True

    def _add_heading(h_text: str) -> None:
        p = doc.add_paragraph()
        r = p.add_run(h_text)
        r.font.name = "Times New Roman"
        r.font.size = Pt(12)
        r.bold = True

    def _add_body(b_text: str, italic: bool = False) -> None:
        p = doc.add_paragraph()
        r = p.add_run(b_text)
        r.font.name = "Times New Roman"
        r.font.size = Pt(11)
        r.italic = italic

    _add_heading("1. Mavjud holat")
    _add_body(str(uz_data.get("mavjud_holat") or ""))

    _add_heading("2. Muammolar")
    for p in uz_data.get("muammolar") or []:
        if isinstance(p, dict):
            _add_body(f"• {p.get('muammo', '')}: {p.get('izoh', '')}")

    _add_heading("3. Davlat siyosati va huquqiy asoslar")
    _add_body(str(uz_data.get("davlat_siyosati") or ""))
    for lw in uz_data.get("huquqiy_asoslar") or []:
        if isinstance(lw, dict):
            flag = " [tekshiring]" if lw.get("tekshirish_kerak") is True else ""
            _add_body(f"• {lw.get('hujjat', '')}{flag} — {lw.get('mohiyati', '')}")

    _add_heading("4. Imkoniyatlar")
    for x in uz_data.get("imkoniyatlar") or []:
        _add_body(f"• {x}")

    _add_heading("5. Ta'sir (aholiga va biznesga)")
    impact = uz_data.get("tasir") if isinstance(uz_data.get("tasir"), dict) else {}
    _add_body(f"Aholiga: {impact.get('aholiga', '')}")
    _add_body(f"Biznesga: {impact.get('biznesga', '')}")

    _add_heading("6. Istiqbollar")
    for x in uz_data.get("istiqbollar") or []:
        _add_body(f"• {x}")

    _add_heading("7. Amaliy takliflar")
    for idx, pr in enumerate(uz_data.get("amaliy_takliflar") or [], start=1):
        if isinstance(pr, dict):
            _add_body(
                f"{idx}. {pr.get('taklif', '')} | Mas'ul: {pr.get('kim_amalga_oshiradi', '')} | "
                f"Kutilgan natija: {pr.get('kutilgan_natija', '')}"
            )

    _add_body(f"{reminder}.", italic=True)

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return str(out_file)

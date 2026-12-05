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

logger = logging.getLogger("ai_slide_bot.extras.startup")

STARTUP_NOT_SUITABLE_MSG = "Bu bo'lim ushbu mavzu uchun mos emas"
STARTUP_DISCLAIMER_MSG = "Bu raqamlar real bozor tadqiqoti emas, taxminiy hisob"

STARTUP_SYSTEM_EXTRA: str = (
    "Siz startap mentorisiz. Barcha pul va bozor raqamlari TAXMINIY bo'lishi shart: "
    "ularni 'taxminiy' deb belgilang va hisob asosini qisqa yozing. "
    "O'zbekiston bozori va so'mdagi narxlarni hisobga oling. "
    "Haqiqiy raqobatchini faqat aniq bilsangiz nomlang."
)

STARTUP_USER_TEMPLATE: str = """MAVZU: {mavzu}  TAHLIL: {tahlil_json}  BYUDJET: {byudjet_darajasi}
JSON: {"mos_emas": false, "mahsulot_nomi": "", "target_audience": "", "mijoz_muammosi": "", "value_proposition": "", "biznes_model": "", "monetizatsiya": ["2-3 usul"], "raqobatchilar": [{"nomi": "", "kuchi": "", "zaifligi": ""}], "raqobat_afzalligi": "", "marketing": ["3-4 kanal"], "mvp": "minimal ishlaydigan versiya nimalardan iborat", "launch_plani_30_kun": [{"hafta": 1, "vazifalar": ["", ""]}, {"hafta": 2, ...}, {"hafta": 3, ...}, {"hafta": 4, ...}], "xarajatlar": [{"modda": "", "summa_som_taxminiy": 0}], "daromad_modeli": {"narx_taxminiy": "", "oylik_mijoz_taxminiy": "", "oylik_daromad_taxminiy": "", "hisob_asosi": ""}, "risklar": [{"risk": "", "yechim": ""}]}
Hamma pul va mijoz raqamlari 'taxminiy' maydonlarda bo'lsin va hisob asosi ochiq yozilsin."""


class StartupAnalysisError(Exception):
    """Startap tahlilini yaratishda yuzaga keladigan xatolik."""


def _extract_json_text(raw_text: str) -> str:
    cleaned = (raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1].strip()
    return cleaned.strip()


def _normalize_budget_level(raw_budget: Any) -> str:
    val = str(raw_budget or "").strip().lower()
    val = val.replace("o'rta", "orta").replace("o‘rta", "orta").replace("oʻrta", "orta")
    if val in ("kichik", "small", "min", "minimal"):
        return "kichik"
    return "orta"


def is_topic_commercial(tahlil_json: dict[str, Any] | None) -> bool:
    """tahlil_json['tijoriy_mi'] == True ekanligini tekshiradi."""
    if not isinstance(tahlil_json, dict):
        return False
    val = tahlil_json.get("tijoriy_mi")
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "ha", "yes", "tijoriy")
    return False


def _format_som(amount: Any) -> str:
    try:
        num = int(round(float(str(amount).replace(" ", "").replace(",", ""))))
        return f"{num:,}".replace(",", " ") + " so'm"
    except Exception:
        txt = str(amount or "").strip()
        return txt if txt else "0 so'm"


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


async def _request_startup_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise StartupAnalysisError("GEMINI_API_KEY topilmadi.")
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


def _normalize_startup_payload(
    raw: dict[str, Any],
    topic: str,
    budget_level: str,
    idea_mode: bool = False,
) -> dict[str, Any]:
    mahsulot_nomi = " ".join(str(raw.get("mahsulot_nomi") or "").strip().split()) or f"{topic} — Smart Yechim"
    target_audience = " ".join(str(raw.get("target_audience") or "").strip().split()) or (
        "O'zbekistondagi kichik va o'rta biznes hamda faol foydalanuvchilar"
    )
    mijoz_muammosi = " ".join(str(raw.get("mijoz_muammosi") or "").strip().split()) or (
        f"«{topic}» bilan bog'liq jarayonlarda vaqt, ma'lumot va xizmat sifatining notekisligi."
    )
    value_proposition = " ".join(str(raw.get("value_proposition") or "").strip().split()) or (
        "Jarayonni soddalashtiradigan, tezkor va o'lchanadigan natija beradigan amaliy platforma/xizmat."
    )
    biznes_model = " ".join(str(raw.get("biznes_model") or "").strip().split()) or (
        "B2B / B2C obuna va xizmat ko'rsatish modeli"
    )

    raw_mon = raw.get("monetizatsiya") if isinstance(raw.get("monetizatsiya"), list) else []
    monetizatsiya = [" ".join(str(x or "").strip().split()) for x in raw_mon if str(x or "").strip()][:3]
    if len(monetizatsiya) < 2:
        monetizatsiya = [
            "Oylik obuna (tarif rejalari)",
            "Qo'shimcha pullik funksiyalar / konsultatsiya",
        ]

    raw_comp = raw.get("raqobatchilar") if isinstance(raw.get("raqobatchilar"), list) else []
    raqobatchilar: list[dict[str, str]] = []
    for c in raw_comp:
        if not isinstance(c, dict):
            continue
        c_nomi = " ".join(str(c.get("nomi") or "").strip().split())
        if not c_nomi:
            continue
        raqobatchilar.append(
            {
                "nomi": c_nomi,
                "kuchi": " ".join(str(c.get("kuchi") or "").strip().split()) or "Bozordagi mavjud tanishuv va tajriba",
                "zaifligi": " ".join(str(c.get("zaifligi") or "").strip().split()) or "Mahalliy moslashuvchanlikning cheklanganligi",
            }
        )
    if not raqobatchilar:
        raqobatchilar.append(
            {
                "nomi": "An'anaviy mahalliy muqobillar va qo'lda yuritiladigan usullar",
                "kuchi": "Odatiy tartib va tanish ish uslubi",
                "zaifligi": "Avtomatlashtirish va tezkor tahlilning sustligi",
            }
        )

    raqobat_afzalligi = " ".join(str(raw.get("raqobat_afzalligi") or "").strip().split()) or (
        "Mahalliy ehtiyojga moslashtirilgan tezkor joriy etish va shaffof natija."
    )

    raw_mkt = raw.get("marketing") if isinstance(raw.get("marketing"), list) else []
    marketing = [" ".join(str(x or "").strip().split()) for x in raw_mkt if str(x or "").strip()][:4]
    if len(marketing) < 3:
        marketing = [
            "Telegram kanallar va sohaga oid guruhlar",
            "Maqsadli ijtimoiy tarmoq reklamalari (Instagram / Facebook)",
            "Hamkor tashkilotlar va tavsiya (referral) dasturi",
        ]

    mvp = " ".join(str(raw.get("mvp") or "").strip().split()) or (
        "Asosiy foydalanuvchi ssenariysini yopadigan ilk ishchi versiya, tezkor aloqa/buyurtma oqimi va natija hisobi."
    )

    raw_plan = raw.get("launch_plani_30_kun") if isinstance(raw.get("launch_plani_30_kun"), list) else []
    plan_30: list[dict[str, Any]] = []
    for idx in range(1, 5):
        found = None
        for item in raw_plan:
            if isinstance(item, dict) and int(item.get("hafta") or 0) == idx:
                found = item
                break
        tasks: list[str] = []
        if isinstance(found, dict) and isinstance(found.get("vazifalar"), list):
            tasks = [" ".join(str(t or "").strip().split()) for t in found["vazifalar"] if str(t or "").strip()]
        if not tasks:
            default_tasks = {
                1: ["Mijoz muammosini tasdiqlash va MVP talablarini belgilash", "Dastlabki prototip va ish rejasini tayyorlash"],
                2: ["MVP ni yig'ish va ichki testdan o'tkazish", "Birinchi sinov foydalanuvchilarini jalb qilish"],
                3: ["Pilot ishga tushirish va fikr-mulohazalarni yig'ish", "Mahsulot va jarayondagi kamchiliklarni tuzatish"],
                4: ["Birinchi pullik/faol mijozlarni jalb qilish", "30 kunlik natijalarni sarhisob qilish va keyingi bosqichni rejalashtirish"],
            }
            tasks = default_tasks[idx]
        plan_30.append({"hafta": idx, "vazifalar": tasks})

    raw_exp = raw.get("xarajatlar") if isinstance(raw.get("xarajatlar"), list) else []
    xarajatlar: list[dict[str, Any]] = []
    for e in raw_exp:
        if not isinstance(e, dict):
            continue
        modda = " ".join(str(e.get("modda") or "").strip().split())
        if not modda:
            continue
        amt_raw = e.get("summa_som_taxminiy")
        if amt_raw is None:
            amt_raw = e.get("summa_som", 0)
        try:
            amt = int(round(float(str(amt_raw).replace(" ", "").replace(",", ""))))
        except Exception:
            amt = 2500000 if budget_level == "kichik" else 8000000
        xarajatlar.append({"modda": modda, "summa_som_taxminiy": max(0, amt)})

    if not xarajatlar:
        if budget_level == "kichik":
            xarajatlar = [
                {"modda": "MVP va texnik/operatsion tayyorlov", "summa_som_taxminiy": 3000000},
                {"modda": "Boshlang'ich marketing va test kampaniyasi", "summa_som_taxminiy": 2000000},
            ]
        else:
            xarajatlar = [
                {"modda": "Mahsulotni ishlab chiqish va joriy etish", "summa_som_taxminiy": 10000000},
                {"modda": "Marketing, savdo va operatsion xarajatlar", "summa_som_taxminiy": 7000000},
            ]

    raw_rev = raw.get("daromad_modeli") if isinstance(raw.get("daromad_modeli"), dict) else {}
    narx_tax = " ".join(str(raw_rev.get("narx_taxminiy") or raw_rev.get("narx") or "").strip().split()) or (
        "150 000 so'm / oy (taxminiy)"
    )
    mijoz_tax = " ".join(str(raw_rev.get("oylik_mijoz_taxminiy") or raw_rev.get("oylik_mijoz") or "").strip().split()) or (
        "25–40 ta faol mijoz (taxminiy)" if budget_level == "kichik" else "80–120 ta faol mijoz (taxminiy)"
    )
    daromad_tax = " ".join(str(raw_rev.get("oylik_daromad_taxminiy") or raw_rev.get("oylik_daromad") or "").strip().split()) or (
        "4 500 000 so'm / oy (taxminiy)" if budget_level == "kichik" else "15 000 000 so'm / oy (taxminiy)"
    )
    hisob_asosi = " ".join(str(raw_rev.get("hisob_asosi") or "").strip().split()) or (
        f"«{budget_level}» byudjet ssenariysi bo'yicha taxminiy mijoz soni va o'rtacha tarifga tayangan hisob."
    )

    raw_risks = raw.get("risklar") if isinstance(raw.get("risklar"), list) else []
    risklar: list[dict[str, str]] = []
    for r in raw_risks:
        if not isinstance(r, dict):
            continue
        r_txt = " ".join(str(r.get("risk") or "").strip().split())
        y_txt = " ".join(str(r.get("yechim") or "").strip().split())
        if r_txt:
            risklar.append(
                {
                    "risk": r_txt,
                    "yechim": y_txt or "Bosqichma-bosqich tekshiruv va zaxira ssenariy qo'llash.",
                }
            )
    if not risklar:
        risklar = [
            {
                "risk": "Mijozlarni jalb qilish xarajatining kutilganidan yuqori bo'lishi",
                "yechim": "Avval eng arzon va yuqori konversiyali kanallarda sinov o'tkazish.",
            },
            {
                "risk": "MVP ishga tushish muddatining cho'zilishi",
                "yechim": "Faqat eng zarur funksiyalarni birinchi bosqichga olish.",
            },
        ]

    return {
        "mavzu": topic,
        "byudjet_darajasi": budget_level,
        "goya_rejimi": bool(idea_mode),
        "mos_emas": False,
        "mahsulot_nomi": mahsulot_nomi,
        "target_audience": target_audience,
        "mijoz_muammosi": mijoz_muammosi,
        "value_proposition": value_proposition,
        "biznes_model": biznes_model,
        "monetizatsiya": monetizatsiya,
        "raqobatchilar": raqobatchilar,
        "raqobat_afzalligi": raqobat_afzalligi,
        "marketing": marketing,
        "mvp": mvp,
        "launch_plani_30_kun": plan_30,
        "xarajatlar": xarajatlar,
        "daromad_modeli": {
            "narx_taxminiy": narx_tax,
            "oylik_mijoz_taxminiy": mijoz_tax,
            "oylik_daromad_taxminiy": daromad_tax,
            "hisob_asosi": hisob_asosi,
        },
        "risklar": risklar,
        "eslatma": STARTUP_DISCLAIMER_MSG,
    }


async def generate_startup_analysis(
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    byudjet_darajasi: str = "orta",
    mavzu: str = "",
    daraja: str = "bakalavr",
    allow_idea_mode: bool = False,
) -> dict[str, Any]:
    """
    Mavzu tijoriy bo'lsa (tahlil_json['tijoriy_mi'] == True) 12 komponentli startap tahlili yaratadi.
    Tijoriy bo'lmasa va allow_idea_mode=False bo'lsa, kredit yechmasdan mos_emas=True qaytaradi.
    """
    analysis = tahlil_json if isinstance(tahlil_json, dict) else {}
    concept = konsepsiya_json if isinstance(konsepsiya_json, dict) else {}
    topic = " ".join((mavzu or analysis.get("mavzu") or "Tanlangan mavzu").strip().split())
    budget = _normalize_budget_level(byudjet_darajasi)
    level = _normalize_daraja(daraja)

    if not is_topic_commercial(analysis) and not allow_idea_mode:
        return {
            "mavzu": topic,
            "byudjet_darajasi": budget,
            "mos_emas": True,
            "kredit_yechildi": False,
            "xabar": STARTUP_NOT_SUITABLE_MSG,
            "taklif_rejim": "mavzu asosida g'oya",
        }

    system_prompt = f"{BASE_RULES.replace('{daraja}', level)}\n\n{STARTUP_SYSTEM_EXTRA}"
    user_prompt = (
        STARTUP_USER_TEMPLATE.replace("{mavzu}", topic)
        .replace("{tahlil_json}", json.dumps(analysis, ensure_ascii=False, indent=2))
        .replace("{byudjet_darajasi}", budget)
    )
    if allow_idea_mode and not is_topic_commercial(analysis):
        user_prompt += (
            "\n\nESLATMA: Mavzu avval notijoriy deb baholangan bo'lsa-da, foydalanuvchi "
            "'mavzu asosida g'oya' rejimida amaliy tijoriy/startap g'oya konsepsiyasini so'radi."
        )

    parsed = await _request_startup_json(system_prompt, user_prompt)
    return _normalize_startup_payload(
        parsed,
        topic=topic,
        budget_level=budget,
        idea_mode=allow_idea_mode and not is_topic_commercial(analysis),
    )


def format_startup_blocks(startup_data: dict[str, Any]) -> list[str]:
    """Startap tahlilini Telegram bloklariga ajratadi; har pul raqami yonida (taxminiy) qo'yiladi."""
    if startup_data.get("mos_emas") is True:
        topic = str(startup_data.get("mavzu") or "Mavzu").strip()
        return [
            f"🚀 <b>Startup tahlili — {topic}</b>\n"
            f"⚠️ <b>{STARTUP_NOT_SUITABLE_MSG}.</b>\n"
            f"Xohlasangiz, <b>«mavzu asosida g'oya»</b> rejimida sinab ko'rishingiz mumkin."
        ]

    topic = str(startup_data.get("mavzu") or "Startup tahlili").strip()
    budget = str(startup_data.get("byudjet_darajasi") or "orta").strip()
    budget_lbl = "o'rta" if budget == "orta" else budget
    mode_tag = " <i>(mavzu asosida g'oya rejimi)</i>" if startup_data.get("goya_rejimi") else ""
    reminder = str(startup_data.get("eslatma") or STARTUP_DISCLAIMER_MSG).strip()

    # 1–4: Mahsulot, auditoriya, muammo, qiymat taklifi
    b1 = (
        f"🚀 <b>Startup tahlili:</b> {topic}{mode_tag}\n"
        f"Byudjet darajasi: <b>{budget_lbl} (taxminiy)</b>\n\n"
        f"<b>1. Mahsulot nomi:</b> {startup_data.get('mahsulot_nomi', '')}\n"
        f"<b>2. Target auditoriya:</b> {startup_data.get('target_audience', '')}\n"
        f"<b>3. Mijoz muammosi:</b> {startup_data.get('mijoz_muammosi', '')}\n"
        f"<b>4. Value proposition:</b> {startup_data.get('value_proposition', '')}"
    )

    # 5–8: Biznes model, monetizatsiya, raqobatchilar, raqobat afzalligi
    mon_list = startup_data.get("monetizatsiya") if isinstance(startup_data.get("monetizatsiya"), list) else []
    mon_str = "; ".join(f"{m} (taxminiy)" for m in mon_list)

    comps = startup_data.get("raqobatchilar") if isinstance(startup_data.get("raqobatchilar"), list) else []
    comp_lines = [
        f"• <b>{c.get('nomi', '')}:</b> kuchi — {c.get('kuchi', '')}; zaifligi — {c.get('zaifligi', '')}"
        for c in comps
        if isinstance(c, dict)
    ]

    b2 = (
        f"<b>5. Biznes model:</b> {startup_data.get('biznes_model', '')}\n"
        f"<b>6. Monetizatsiya:</b> {mon_str}\n"
        f"<b>7. Raqobatchilar:</b>\n" + ("\n".join(comp_lines) if comp_lines else "• Ko'rsatilmagan") + "\n"
        f"<b>8. Raqobat afzalligi:</b> {startup_data.get('raqobat_afzalligi', '')}"
    )

    # 9–10: Marketing va MVP
    mkt_list = startup_data.get("marketing") if isinstance(startup_data.get("marketing"), list) else []
    mkt_str = ", ".join(str(x) for x in mkt_list)
    b3 = (
        f"<b>9. Marketing kanallari:</b> {mkt_str}\n"
        f"<b>10. MVP:</b> {startup_data.get('mvp', '')}"
    )

    # 11: 30 kunlik launch plani
    plan = startup_data.get("launch_plani_30_kun") if isinstance(startup_data.get("launch_plani_30_kun"), list) else []
    plan_lines: list[str] = ["<b>11. 30 kunlik launch plani:</b>"]
    for wk in plan:
        if not isinstance(wk, dict):
            continue
        h_num = wk.get("hafta", "")
        tasks = wk.get("vazifalar") if isinstance(wk.get("vazifalar"), list) else []
        plan_lines.append(f"• <b>{h_num}-hafta:</b> " + "; ".join(str(t) for t in tasks))
    b4 = "\n".join(plan_lines)

    # 12: Xarajatlar, daromad modeli, risklar + majburiy yakuniy eslatma
    exps = startup_data.get("xarajatlar") if isinstance(startup_data.get("xarajatlar"), list) else []
    exp_lines = [
        f"• {e.get('modda', '')}: <b>{_format_som(e.get('summa_som_taxminiy', 0))} (taxminiy)</b>"
        for e in exps
        if isinstance(e, dict)
    ]
    rev = startup_data.get("daromad_modeli") if isinstance(startup_data.get("daromad_modeli"), dict) else {}
    risks = startup_data.get("risklar") if isinstance(startup_data.get("risklar"), list) else []
    risk_lines = [
        f"• <b>Risk:</b> {r.get('risk', '')} → <i>Yechim:</i> {r.get('yechim', '')}"
        for r in risks
        if isinstance(r, dict)
    ]

    b5 = (
        "<b>12. Xarajatlar, daromad modeli va risklar:</b>\n"
        "<i>Xarajatlar (taxminiy):</i>\n"
        + ("\n".join(exp_lines) if exp_lines else "• Kiritilmagan")
        + "\n<i>Daromad modeli (taxminiy):</i>\n"
        f"• Narx: <b>{rev.get('narx_taxminiy', '')} (taxminiy)</b>\n"
        f"• Oylik mijoz: <b>{rev.get('oylik_mijoz_taxminiy', '')} (taxminiy)</b>\n"
        f"• Oylik daromad: <b>{rev.get('oylik_daromad_taxminiy', '')} (taxminiy)</b>\n"
        f"• Hisob asosi: {rev.get('hisob_asosi', '')}\n"
        "<i>Risklar:</i>\n"
        + ("\n".join(risk_lines) if risk_lines else "• Kiritilmagan")
        + f"\n\n📌 <i>{reminder}.</i>"
    )

    return [b1, b2, b3, b4, b5]


def build_startup_docx(
    startup_data: dict[str, Any],
    output_path: str | Path = "startup_tahlili.docx",
) -> str:
    """Startap tahlilini .docx hujjat ko'rinishida saqlaydi."""
    doc = Document()
    for section in doc.sections:
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)

    topic = str(startup_data.get("mavzu") or "Startup tahlili").strip()
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(f"STARTUP TAHLILI — {topic}")
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(15)
    r_title.bold = True

    def _add_p(text: str, bold: bool = False, italic: bool = False, size: int = 11) -> None:
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.font.name = "Times New Roman"
        r.font.size = Pt(size)
        r.bold = bold
        r.italic = italic

    if startup_data.get("mos_emas") is True:
        _add_p(f"{STARTUP_NOT_SUITABLE_MSG}.", bold=True, size=12)
    else:
        for lbl, key in (
            ("1. Mahsulot nomi", "mahsulot_nomi"),
            ("2. Target auditoriya", "target_audience"),
            ("3. Mijoz muammosi", "mijoz_muammosi"),
            ("4. Value proposition", "value_proposition"),
            ("5. Biznes model", "biznes_model"),
            ("8. Raqobat afzalligi", "raqobat_afzalligi"),
            ("10. MVP", "mvp"),
        ):
            _add_p(f"{lbl}: {startup_data.get(key, '')}")

        mon_list = startup_data.get("monetizatsiya") or []
        _add_p("6. Monetizatsiya (taxminiy): " + "; ".join(f"{x} (taxminiy)" for x in mon_list))

        _add_p("7. Raqobatchilar:", bold=True)
        for c in startup_data.get("raqobatchilar") or []:
            if isinstance(c, dict):
                _add_p(f"• {c.get('nomi', '')} — Kuchi: {c.get('kuchi', '')} | Zaifligi: {c.get('zaifligi', '')}")

        mkt_list = startup_data.get("marketing") or []
        _add_p("9. Marketing kanallari: " + ", ".join(str(x) for x in mkt_list))

        _add_p("11. 30 kunlik launch plani:", bold=True)
        for wk in startup_data.get("launch_plani_30_kun") or []:
            if isinstance(wk, dict):
                tasks = "; ".join(str(t) for t in (wk.get("vazifalar") or []))
                _add_p(f"• {wk.get('hafta', '')}-hafta: {tasks}")

        _add_p("12. Xarajatlar, daromad modeli va risklar:", bold=True)
        for e in startup_data.get("xarajatlar") or []:
            if isinstance(e, dict):
                _add_p(f"• {e.get('modda', '')}: {_format_som(e.get('summa_som_taxminiy', 0))} (taxminiy)")

        rev = startup_data.get("daromad_modeli") or {}
        if isinstance(rev, dict):
            _add_p(f"• Narx (taxminiy): {rev.get('narx_taxminiy', '')} (taxminiy)")
            _add_p(f"• Oylik mijoz (taxminiy): {rev.get('oylik_mijoz_taxminiy', '')} (taxminiy)")
            _add_p(f"• Oylik daromad (taxminiy): {rev.get('oylik_daromad_taxminiy', '')} (taxminiy)")
            _add_p(f"• Hisob asosi: {rev.get('hisob_asosi', '')}")

        for r in startup_data.get("risklar") or []:
            if isinstance(r, dict):
                _add_p(f"• Risk: {r.get('risk', '')} | Yechim: {r.get('yechim', '')}")

        _add_p(f"{startup_data.get('eslatma') or STARTUP_DISCLAIMER_MSG}.", italic=True)

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return str(out_file)

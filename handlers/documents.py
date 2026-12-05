# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\handlers\documents.py
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from aiogram import Router
from aiogram.types import FSInputFile, Message

from ai.referat_generator import (
    ReferatGenerationError,
    build_referat_plan,
    generate_referat_references,
    generate_referat_section,
)
from documents.docx_builder import build_referat_docx

router = Router(name="documents")
logger = logging.getLogger("ai_slide_bot.handlers.documents")

REFERAT_CREDIT_COST: dict[int, int] = {
    10: 2,
    15: 3,
    20: 4,
    25: 5,
}



async def _generate_section_with_retry(
    mavzu: str,
    daraja: str,
    hajm_bet: int,
    sec_plan: dict,
    prev_summary: str = "",
    tahlil_json: dict | None = None,
    konsepsiya_json: dict | None = None,
):
    title = str((sec_plan or {}).get("sarlavha") or "Bo'lim").strip()
    call_kwargs = {
        "mavzu": mavzu,
        "daraja": daraja,
        "hajm_bet": hajm_bet,
        "sec_plan": sec_plan,
        "section_plan": sec_plan,
        "reja_bolim": sec_plan,
        "prev_summary": prev_summary,
        "oldingi_qisqacha": prev_summary,
        "oldingi_xulosa": prev_summary,
        "tahlil_json": tahlil_json,
        "konsepsiya_json": konsepsiya_json,
    }
    _sig = inspect.signature(generate_referat_section)
    filtered_kwargs = {k: v for k, v in call_kwargs.items() if k in _sig.parameters}

    last_err = None
    for _attempt in range(2):
        try:
            res = await generate_referat_section(**filtered_kwargs)
            if isinstance(res, dict):
                res.setdefault("sarlavha", title)
                if not isinstance(res.get("matn"), list) or not res.get("matn"):
                    raw_txt = str(res.get("text") or res.get("content") or "").strip()
                    res["matn"] = [ln.strip() for ln in raw_txt.splitlines() if ln.strip()] or [
                        f"{title} yuzasidan «{mavzu}» mavzusi bo'yicha tahliliy ma'lumotlar."
                    ]
                res.setdefault("qisqacha", str(res["matn"][0])[:180])
                return res
            txt = str(res or "").strip()
            paras = [ln.strip() for ln in txt.splitlines() if ln.strip()] or [txt]
            return {"sarlavha": title, "matn": paras, "qisqacha": paras[0][:180]}
        except Exception as exc:
            last_err = exc
    raise last_err

async def handle_referat_request(
    message: Message,
    mavzu: str,
    muallif: str,
    muassasa: str,
    daraja: str,
    hajm_bet: int,
    tahlil_json: dict[str, Any],
    konsepsiya_json: dict[str, Any],
    deduct_credits_fn: Callable[[int, int], Awaitable[bool]] | None = None,
    output_dir: str | Path = "generated_docs",
) -> str:
    """
    Referatni bosqichma-bosqich yaratadi:
    1. Reja tuzadi
    2. Har bir bo'limni ketma-ket yaratadi va progressni ("2/6 bo'lim tayyor") yuboradi
    3. Xato bo'lsa faqat shu bo'limni qayta urinadi
    4. Barcha bo'limlar tugagach kreditni yechadi, .docx yaratadi va ogohlantirish chiqaradi
    """
    user_id = message.from_user.id if message.from_user else 0
    progress_msg = await message.answer("Referat rejasi tuzilmoqda...")

    plan = await build_referat_plan(
        mavzu=mavzu,
        daraja=daraja,
        hajm_bet=hajm_bet,
        tahlil_json=tahlil_json,
        konsepsiya_json=konsepsiya_json,
    )

    total_sections = len(plan)
    completed_sections: list[dict[str, Any]] = []
    prev_summary = ""

    import asyncio as _asyncio

    try:
        await progress_msg.edit_text(f"Barcha {total_sections} ta bo'lim va adabiyotlar parallel tayyorlanmoqda...")
    except Exception:
        pass

    sec_tasks = [
        _generate_section_with_retry(
            mavzu=mavzu,
            daraja=daraja,
            hajm_bet=hajm_bet,
            sec_plan=s_item,
            prev_summary=f"{mavzu} ({daraja}, {hajm_bet} bet) — bo'lim {idx}/{total_sections}",
            tahlil_json=tahlil_json,
            konsepsiya_json=konsepsiya_json,
        )
        for idx, s_item in enumerate(plan, start=1)
    ]

    gathered_sections, adabiyotlar = await _asyncio.gather(
        _asyncio.gather(*sec_tasks),
        generate_referat_references(mavzu=mavzu, daraja=daraja),
    )

    completed_sections = [item for item in gathered_sections if isinstance(item, dict)]

    try:
        await progress_msg.edit_text(f"{len(completed_sections)}/{total_sections} bo'lim tayyor, .docx yig'ilmoqda...")
    except Exception:
        pass

    referat_payload = {
        "mavzu": mavzu,
        "muallif": muallif,
        "muassasa": muassasa,
        "daraja": daraja,
        "hajm_bet": hajm_bet,
        "bolimlar": completed_sections,
        "adabiyotlar": adabiyotlar,
    }

    safe_name = f"referat_{user_id}_{int(hajm_bet)}bet.docx"
    docx_path = build_referat_docx(
        data=referat_payload,
        output_path=Path(output_dir) / safe_name,
    )

    await message.answer_document(
        document=FSInputFile(docx_path),
        caption=f"«{mavzu}» mavzusidagi referat ({hajm_bet} bet) tayyor.",
    )
    await message.answer("Adabiyotlarni mustaqil tekshiring")
    return docx_path

if "DOC_BUTTON_TO_TYPE" not in globals():
    DOC_BUTTON_TO_TYPE = {
        "📄 Mustaqil Ish Yaratish": "mustaqil_ish",
        "Mustaqil ish": "mustaqil_ish",
        "📚 Referat Yaratish": "referat",
        "Referat": "referat",
        "📘 Kurs ishi yaratish": "kurs_ishi",
        "Kurs ishi": "kurs_ishi",
        "📗 Diplom ishi yaratish": "diplom_ishi",
        "Diplom ishi": "diplom_ishi",
        "✅ Maqola yaratish": "maqola",
        "Maqola": "maqola",
        "🎓 Tezis yaratish": "tezis",
        "Tezis": "tezis",
        "Essе": "esse",
        "Esse": "esse",
    }


def create_documents_router(*args, **kwargs):
    return router


from aiogram import F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message


class _DocFSM(StatesGroup):
    waiting_topic = State()
    waiting_meta = State()


@router.message(F.text.in_(list(DOC_BUTTON_TO_TYPE.keys())))
async def _on_doc_button(message: Message, state: FSMContext) -> None:
    doc_type = DOC_BUTTON_TO_TYPE.get(message.text or "", "mustaqil_ish")
    await state.clear()
    await state.update_data(doc_type=doc_type, doc_label=message.text or "Hujjat")
    await state.set_state(_DocFSM.waiting_topic)
    await message.answer(
        f"📄 <b>{message.text}</b>\n\n"
        "Mavzuni yuboring (masalan: <i>Tijorat banklarida kredit portfelini boshqarish</i>):",
        parse_mode="HTML",
    )


@router.message(StateFilter(_DocFSM.waiting_topic), F.text)
async def _on_doc_topic(message: Message, state: FSMContext) -> None:
    topic = (message.text or "").strip()
    if not topic or topic in DOC_BUTTON_TO_TYPE or topic.startswith("/"):
        await message.answer("Iltimos, hujjat mavzusini matn ko'rinishida kiriting.")
        return
    await state.update_data(topic=topic)
    await state.set_state(_DocFSM.waiting_meta)
    await message.answer(
        "✍️ <b>Muallif (F.I.Sh.), Muassasa (OTM) va Bet sonini</b> bitta xabarda yuboring "
        "(vergul bilan ajrating)\n"
        "Masalan: <i>Umarjonov Iskandar, Turon Xalqaro Universiteti, 12</i>\n"
        "Yoki tez boshlash uchun <b>-</b> deb yuboring.",
        parse_mode="HTML",
    )


@router.message(StateFilter(_DocFSM.waiting_meta), F.text)
async def _on_doc_meta(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    data = await state.get_data()
    topic = data.get("topic") or "Mustaqil ish"
    doc_type = data.get("doc_type") or "mustaqil_ish"
    await state.clear()

    muallif = "Umarjonov Iskandar Sobirjon o'g'li"
    muassasa = "Turon Xalqaro Universiteti"
    allowed_pages = (10, 15, 20, 25)
    hajm_bet = 15 if doc_type == "referat" else 10

    if raw and raw != "-":
        parts = [x.strip() for x in raw.split(",") if x.strip()]
        if len(parts) >= 1:
            muallif = parts[0]
        if len(parts) >= 2:
            muassasa = parts[1]
        if len(parts) >= 3:
            digits = "".join(ch for ch in parts[2] if ch.isdigit())
            if digits:
                val = int(digits)
                hajm_bet = min(allowed_pages, key=lambda x: abs(x - val))

    daraja = {
        "mustaqil_ish": "bakalavr",
        "referat": "bakalavr",
        "kurs_ishi": "bakalavr",
        "diplom_ishi": "magistr",
        "maqola": "magistr",
        "tezis": "bakalavr",
        "esse": "bakalavr",
    }.get(doc_type, "bakalavr")

    tahlil_json = {
        "mavzu": topic,
        "hujjat_turi": doc_type,
        "hujjat_nomi": "REFERAT" if doc_type == "referat" else "MUSTAQIL ISH",
        "muallif": muallif,
        "muassasa": muassasa,
        "daraja": daraja,
        "hajm_bet": hajm_bet,
    }
    konsepsiya_json = {
        "hujjat_turi": doc_type,
        "uslub": "akademik_gost",
        "hajm_bet": hajm_bet,
    }

    import asyncio as _net_asyncio
    last_exc = None
    for _attempt in range(3):
        try:
            await handle_referat_request(
                message=message,
                mavzu=topic,
                muallif=muallif,
                muassasa=muassasa,
                daraja=daraja,
                hajm_bet=hajm_bet,
                tahlil_json=tahlil_json,
                konsepsiya_json=konsepsiya_json,
            )
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            err_txt = str(exc)
            if ("WinError 64" in err_txt or "ClientOSError" in err_txt or "network name is no longer available" in err_txt) and _attempt < 2:
                await _net_asyncio.sleep(1.5 * (_attempt + 1))
                continue
            break
    if last_exc is not None:
        await message.answer(f"❌ Hujjat yaratishda xatolik yuz berdi: {last_exc}")

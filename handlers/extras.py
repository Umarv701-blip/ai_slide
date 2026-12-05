from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import aiosqlite
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, Message

from ai.extras.case_study import (
    build_case_study_docx,
    format_case_study_blocks,
    generate_case_studies,
)
from ai.extras.defense_speech import (
    build_defense_speech_docx,
    format_defense_speech_sections,
    generate_defense_speech,
)
from ai.extras.glossary import (
    build_glossary_docx,
    format_glossary_list_lines,
    generate_glossary,
)
from ai.extras.ideas import (
    build_ideas_docx,
    format_ideas_page_text,
    generate_innovative_ideas,
)
from ai.extras.qa import (
    build_qa_docx,
    format_qa_page_text,
    generate_qa_session,
)
from ai.extras.startup import (
    build_startup_docx,
    format_startup_blocks,
    generate_startup_analysis,
)
from ai.extras.uzbekistan_analysis import (
    build_uzbekistan_analysis_docx,
    format_uzbekistan_analysis_blocks,
    generate_uzbekistan_analysis,
)
from ai.extras.video_script import (
    build_video_script_docx,
    format_video_script_lines,
    generate_video_script,
)
from keyboards import (
    EXTRAS_ITEMS,
    case_study_docx_keyboard,
    defense_speech_docx_keyboard,
    extras_menu_keyboard,
    glossary_docx_keyboard,
    ideas_pagination_keyboard,
    qa_pagination_keyboard,
    startup_budget_keyboard,
    startup_docx_keyboard,
    startup_idea_mode_keyboard,
    uzbekistan_analysis_docx_keyboard,
    video_duration_keyboard,
    video_script_docx_keyboard,
)

router = Router(name="extras")


class ExtrasStates(StatesGroup):
    waiting_topic = State()


def _get_db_path() -> str:
    return (os.environ.get("SQLITE_DB_PATH") or "bot_data.db").strip()


async def _load_latest_context_from_db(
    user_id: int,
) -> tuple[str, dict[str, Any] | None, dict[str, Any] | None, Any]:
    db_path = _get_db_path()
    if not Path(db_path).exists():
        return "", None, None, None

    try:
        async with aiosqlite.connect(db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT name FROM sqlite_master WHERE type='table'") as cur:
                tables = {str(r["name"]) for r in await cur.fetchall()}

            for tbl in ("analyses", "sessions", "user_context", "history", "projects"):
                if tbl not in tables:
                    continue
                async with db.execute(f"PRAGMA table_info({tbl})") as pcur:
                    cols = {str(r["name"]) for r in await pcur.fetchall()}
                if "user_id" not in cols:
                    continue
                order_col = "id" if "id" in cols else ("rowid" if "rowid" in cols else None)
                order_sql = f" ORDER BY {order_col} DESC" if order_col else ""
                async with db.execute(
                    f"SELECT * FROM {tbl} WHERE user_id = ?{order_sql} LIMIT 1",
                    (user_id,),
                ) as rcur:
                    row = await rcur.fetchone()
                if not row:
                    continue

                row_dict = dict(row)
                mavzu = str(row_dict.get("mavzu") or row_dict.get("topic") or "").strip()

                tahlil: dict[str, Any] | None = None
                for k in ("tahlil_json", "analysis_json", "tahlil"):
                    raw_val = row_dict.get(k)
                    if isinstance(raw_val, dict):
                        tahlil = raw_val
                        break
                    if isinstance(raw_val, str) and raw_val.strip():
                        try:
                            parsed = json.loads(raw_val)
                            if isinstance(parsed, dict):
                                tahlil = parsed
                                break
                        except Exception:
                            pass

                konsepsiya: dict[str, Any] | None = None
                for k in ("konsepsiya_json", "concept_json", "konsepsiya"):
                    raw_val = row_dict.get(k)
                    if isinstance(raw_val, dict):
                        konsepsiya = raw_val
                        break
                    if isinstance(raw_val, str) and raw_val.strip():
                        try:
                            parsed = json.loads(raw_val)
                            if isinstance(parsed, dict):
                                konsepsiya = parsed
                                break
                        except Exception:
                            pass

                slaydlar: Any = None
                for k in ("slaydlar_json", "slides_json", "slaydlar"):
                    raw_val = row_dict.get(k)
                    if isinstance(raw_val, (dict, list)):
                        slaydlar = raw_val
                        break
                    if isinstance(raw_val, str) and raw_val.strip():
                        try:
                            slaydlar = json.loads(raw_val)
                            break
                        except Exception:
                            pass

                if not mavzu and isinstance(tahlil, dict):
                    mavzu = str(tahlil.get("mavzu") or "").strip()
                if mavzu or tahlil or konsepsiya or slaydlar:
                    return mavzu, tahlil, konsepsiya, slaydlar
    except Exception:
        return "", None, None, None

    return "", None, None, None


async def _get_or_resolve_context(
    user_id: int,
    state: FSMContext,
) -> tuple[str, dict[str, Any] | None, dict[str, Any] | None, Any, str, str, str]:
    data = await state.get_data()
    mavzu = str(data.get("mavzu") or "").strip()
    tahlil = data.get("tahlil_json") if isinstance(data.get("tahlil_json"), dict) else None
    konsepsiya = data.get("konsepsiya_json") if isinstance(data.get("konsepsiya_json"), dict) else None
    slaydlar = data.get("slaydlar_json")
    muallif = str(data.get("muallif") or "Muallif").strip()
    muassasa = str(data.get("muassasa") or "Oliy ta'lim muassasasi").strip()
    daraja = str(data.get("daraja") or "bakalavr").strip()

    if not mavzu or tahlil is None or konsepsiya is None or slaydlar is None:
        db_mavzu, db_tahlil, db_konsepsiya, db_slaydlar = await _load_latest_context_from_db(user_id)
        if not mavzu and db_mavzu:
            mavzu = db_mavzu
        if tahlil is None and isinstance(db_tahlil, dict):
            tahlil = db_tahlil
        if konsepsiya is None and isinstance(db_konsepsiya, dict):
            konsepsiya = db_konsepsiya
        if slaydlar is None and db_slaydlar is not None:
            slaydlar = db_slaydlar

    return mavzu, tahlil, konsepsiya, slaydlar, muallif, muassasa, daraja


@router.message(F.text == "Qo'shimcha materiallar")
async def open_extras_menu_message(message: Message, state: FSMContext) -> None:
    user_id = message.from_user.id if message.from_user else message.chat.id
    mavzu, tahlil, konsepsiya, _, _, _, _ = await _get_or_resolve_context(user_id, state)
    if not mavzu and not tahlil and not konsepsiya:
        await state.set_state(ExtrasStates.waiting_topic)
        await state.update_data(pending_action="menu")
        await message.answer(
            "Bazadan oldingi tahlil yoki konsepsiya topilmadi. Iltimos, avval mavzuni kiriting:"
        )
        return

    await message.answer(
        f"<b>Qo'shimcha materiallar</b> — mavzu: <b>{mavzu or 'Faol loyiha'}</b>\nKerakli bo'limni tanlang:",
        reply_markup=extras_menu_keyboard(),
    )


@router.callback_query(F.data == "extras:back_menu")
async def cb_back_extras_menu(callback: CallbackQuery) -> None:
    if callback.message:
        await callback.message.edit_text(
            "<b>Qo'shimcha materiallar</b>\nKerakli bo'limni tanlang:",
            reply_markup=extras_menu_keyboard(),
        )
    await callback.answer()


async def _send_startup_to_chat(
    bot: Any,
    chat_id: int,
    user_id: int,
    state: FSMContext,
    budget: str = "orta",
    allow_idea_mode: bool = False,
) -> None:
    mavzu, tahlil, konsepsiya, _, _, _, daraja = await _get_or_resolve_context(user_id, state)
    if not mavzu and not tahlil and not konsepsiya:
        await state.set_state(ExtrasStates.waiting_topic)
        await state.update_data(pending_action="startup_analysis", pending_budget=budget)
        await bot.send_message(
            chat_id=chat_id,
            text="Startup tahlilini tayyorlash uchun avval mavzuni kiriting:",
        )
        return

    startup_data = await generate_startup_analysis(
        tahlil_json=tahlil,
        konsepsiya_json=konsepsiya,
        byudjet_darajasi=budget,
        mavzu=mavzu,
        daraja=daraja,
        allow_idea_mode=allow_idea_mode,
    )

    if startup_data.get("mos_emas") is True:
        blocks = format_startup_blocks(startup_data)
        for idx, blk_text in enumerate(blocks):
            is_last = idx == len(blocks) - 1
            await bot.send_message(
                chat_id=chat_id,
                text=blk_text,
                reply_markup=startup_idea_mode_keyboard(budget=budget) if is_last else None,
            )
        return

    await state.update_data(
        last_startup_analysis=startup_data,
        mavzu=startup_data.get("mavzu") or mavzu,
    )
    blocks = format_startup_blocks(startup_data)
    for idx, blk_text in enumerate(blocks):
        is_last = idx == len(blocks) - 1
        await bot.send_message(
            chat_id=chat_id,
            text=blk_text,
            reply_markup=startup_docx_keyboard() if is_last else None,
        )


@router.callback_query(F.data == "extras:startup_analysis")
async def cb_select_startup_analysis(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    mavzu, tahlil, konsepsiya, _, _, _, _ = await _get_or_resolve_context(user_id, state)
    if not mavzu and not tahlil and not konsepsiya:
        await state.set_state(ExtrasStates.waiting_topic)
        await state.update_data(pending_action="startup_analysis", pending_budget="orta")
        if callback.message:
            await callback.message.answer(
                "Startup tahlili uchun avval mavzuni kiriting (oxirgi tahlil bazada topilmadi):"
            )
        await callback.answer()
        return

    if callback.message:
        await callback.message.answer(
            f"<b>Startup tahlili</b> («{mavzu}»)\nByudjet darajasini tanlang:",
            reply_markup=startup_budget_keyboard(),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("extras:startup_b:"))
async def cb_startup_budget_selected(callback: CallbackQuery, state: FSMContext) -> None:
    budget = (callback.data or "").split(":")[-1]
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    await callback.answer()
    if callback.bot and chat_id:
        await _send_startup_to_chat(
            bot=callback.bot,
            chat_id=chat_id,
            user_id=user_id,
            state=state,
            budget=budget,
            allow_idea_mode=False,
        )


@router.callback_query(F.data.startswith("extras:startup_idea:"))
async def cb_startup_idea_mode_selected(callback: CallbackQuery, state: FSMContext) -> None:
    budget = (callback.data or "").split(":")[-1]
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    await callback.answer("Mavzu asosida g'oya rejimi")
    if callback.bot and chat_id:
        await _send_startup_to_chat(
            bot=callback.bot,
            chat_id=chat_id,
            user_id=user_id,
            state=state,
            budget=budget,
            allow_idea_mode=True,
        )


@router.callback_query(F.data == "extras:startup_docx")
async def cb_startup_docx(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    data = await state.get_data()
    startup_data = data.get("last_startup_analysis")

    if not isinstance(startup_data, dict):
        mavzu, tahlil, konsepsiya, _, _, _, daraja = await _get_or_resolve_context(user_id, state)
        startup_data = await generate_startup_analysis(
            tahlil_json=tahlil,
            konsepsiya_json=konsepsiya,
            byudjet_darajasi="orta",
            mavzu=mavzu,
            daraja=daraja,
            allow_idea_mode=True,
        )

    docx_path = build_startup_docx(
        startup_data=startup_data,
        output_path=Path("generated_docs") / f"startup_tahlili_{user_id}.docx",
    )
    if callback.bot and chat_id:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(docx_path),
            caption="Startup tahlili — .docx",
        )
    await callback.answer("DOCX tayyor")


async def _send_ideas_page_to_chat(
    bot: Any,
    chat_id: int,
    user_id: int,
    state: FSMContext,
    page: int = 0,
    edit_message: Message | None = None,
) -> None:
    data = await state.get_data()
    ideas_data = data.get("last_ideas")
    mavzu, tahlil, konsepsiya, _, _, _, daraja = await _get_or_resolve_context(user_id, state)

    if not isinstance(ideas_data, dict):
        if not mavzu and not tahlil and not konsepsiya:
            await state.set_state(ExtrasStates.waiting_topic)
            await state.update_data(pending_action="innovations")
            await bot.send_message(
                chat_id=chat_id,
                text="Innovatsion g'oyalar tayyorlash uchun avval mavzuni kiriting:",
            )
            return

        await bot.send_message(
            chat_id=chat_id,
            text=f"«{mavzu}» mavzusi uchun 10 ta innovatsion g'oya tayyorlanmoqda...",
        )
        ideas_data = await generate_innovative_ideas(
            tahlil_json=tahlil,
            konsepsiya_json=konsepsiya,
            mavzu=mavzu,
            daraja=daraja,
        )
        await state.update_data(last_ideas=ideas_data, mavzu=ideas_data.get("mavzu") or mavzu)

    page_text, cur_page, total_pages = format_ideas_page_text(ideas_data, page=page)
    markup = ideas_pagination_keyboard(current_page=cur_page, total_pages=total_pages)

    if edit_message is not None:
        await edit_message.edit_text(page_text, reply_markup=markup)
    else:
        await bot.send_message(chat_id=chat_id, text=page_text, reply_markup=markup)


@router.callback_query(F.data == "extras:innovations")
async def cb_select_innovations(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    await callback.answer()
    if callback.bot and chat_id:
        await _send_ideas_page_to_chat(
            bot=callback.bot,
            chat_id=chat_id,
            user_id=user_id,
            state=state,
            page=0,
            edit_message=None,
        )


@router.callback_query(F.data.startswith("extras:ideas_page:"))
async def cb_ideas_paginate(callback: CallbackQuery, state: FSMContext) -> None:
    raw_pg = (callback.data or "").split(":")[-1]
    try:
        pg = int(raw_pg)
    except ValueError:
        pg = 0

    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    await callback.answer()
    if callback.bot and chat_id:
        await _send_ideas_page_to_chat(
            bot=callback.bot,
            chat_id=chat_id,
            user_id=user_id,
            state=state,
            page=pg,
            edit_message=callback.message,
        )


@router.callback_query(F.data == "extras:ideas_docx")
async def cb_ideas_docx(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    data = await state.get_data()
    ideas_data = data.get("last_ideas")

    if not isinstance(ideas_data, dict):
        mavzu, tahlil, konsepsiya, _, _, _, daraja = await _get_or_resolve_context(user_id, state)
        ideas_data = await generate_innovative_ideas(
            tahlil_json=tahlil,
            konsepsiya_json=konsepsiya,
            mavzu=mavzu,
            daraja=daraja,
        )

    docx_path = build_ideas_docx(
        ideas_data=ideas_data,
        output_path=Path("generated_docs") / f"innovatsion_goyalar_{user_id}.docx",
    )
    if callback.bot and chat_id:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(docx_path),
            caption="Innovatsion g'oyalar (10 ta) — .docx",
        )
    await callback.answer("DOCX tayyor")


async def _send_uzbekistan_analysis_to_chat(
    bot: Any,
    chat_id: int,
    user_id: int,
    state: FSMContext,
) -> None:
    mavzu, tahlil, konsepsiya, _, _, _, daraja = await _get_or_resolve_context(user_id, state)
    if not mavzu and not tahlil and not konsepsiya:
        await state.set_state(ExtrasStates.waiting_topic)
        await state.update_data(pending_action="uzbekistan_analysis")
        await bot.send_message(
            chat_id=chat_id,
            text="O'zbekiston tahlilini tayyorlash uchun avval mavzuni kiriting (oxirgi tahlil bazada topilmadi):",
        )
        return

    await bot.send_message(
        chat_id=chat_id,
        text=f"«{mavzu}» mavzusi bo'yicha O'zbekiston tahlili tayyorlanmoqda...",
    )
    uz_data = await generate_uzbekistan_analysis(
        tahlil_json=tahlil,
        konsepsiya_json=konsepsiya,
        daraja=daraja,
        mavzu=mavzu,
    )
    await state.update_data(
        last_uz_analysis=uz_data,
        mavzu=uz_data.get("mavzu") or mavzu,
    )

    blocks = format_uzbekistan_analysis_blocks(uz_data)
    for idx, blk_text in enumerate(blocks):
        is_last = idx == len(blocks) - 1
        await bot.send_message(
            chat_id=chat_id,
            text=blk_text,
            reply_markup=uzbekistan_analysis_docx_keyboard() if is_last else None,
        )


@router.callback_query(F.data == "extras:uzbekistan_analysis")
async def cb_select_uzbekistan_analysis(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    await callback.answer()
    if callback.bot and chat_id:
        await _send_uzbekistan_analysis_to_chat(
            bot=callback.bot,
            chat_id=chat_id,
            user_id=user_id,
            state=state,
        )


@router.callback_query(F.data == "extras:uz_analysis_docx")
async def cb_uzbekistan_analysis_docx(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    data = await state.get_data()
    uz_data = data.get("last_uz_analysis")

    if not isinstance(uz_data, dict):
        mavzu, tahlil, konsepsiya, _, _, _, daraja = await _get_or_resolve_context(user_id, state)
        uz_data = await generate_uzbekistan_analysis(
            tahlil_json=tahlil,
            konsepsiya_json=konsepsiya,
            daraja=daraja,
            mavzu=mavzu,
        )

    docx_path = build_uzbekistan_analysis_docx(
        uz_data=uz_data,
        output_path=Path("generated_docs") / f"ozbekiston_tahlili_{user_id}.docx",
    )
    if callback.bot and chat_id:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(docx_path),
            caption="O'zbekiston tahlili — .docx",
        )
    await callback.answer("DOCX tayyor")


async def _send_case_study_to_chat(
    bot: Any,
    chat_id: int,
    user_id: int,
    state: FSMContext,
) -> None:
    mavzu, tahlil, konsepsiya, _, _, _, daraja = await _get_or_resolve_context(user_id, state)
    if not mavzu and not tahlil and not konsepsiya:
        await state.set_state(ExtrasStates.waiting_topic)
        await state.update_data(pending_action="case_study")
        await bot.send_message(
            chat_id=chat_id,
            text="Case study tayyorlash uchun avval mavzuni kiriting (oxirgi tahlil bazada topilmadi):",
        )
        return

    await bot.send_message(
        chat_id=chat_id,
        text=f"«{mavzu}» mavzusi bo'yicha real case study misollari tekshirilmoqda...",
    )
    case_data = await generate_case_studies(
        tahlil_json=tahlil,
        konsepsiya_json=konsepsiya,
        mavzu=mavzu,
        daraja=daraja,
    )
    await state.update_data(
        last_case_study=case_data,
        mavzu=case_data.get("mavzu") or mavzu,
    )

    blocks = format_case_study_blocks(case_data)
    show_docx = case_data.get("mos_emas") is not True
    for idx, blk_text in enumerate(blocks):
        is_last = idx == len(blocks) - 1
        await bot.send_message(
            chat_id=chat_id,
            text=blk_text,
            reply_markup=case_study_docx_keyboard() if (is_last and show_docx) else None,
        )


@router.callback_query(F.data == "extras:case_study")
async def cb_select_case_study(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    await callback.answer()
    if callback.bot and chat_id:
        await _send_case_study_to_chat(
            bot=callback.bot,
            chat_id=chat_id,
            user_id=user_id,
            state=state,
        )


@router.callback_query(F.data == "extras:case_study_docx")
async def cb_case_study_docx(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    data = await state.get_data()
    case_data = data.get("last_case_study")

    if not isinstance(case_data, dict):
        mavzu, tahlil, konsepsiya, _, _, _, daraja = await _get_or_resolve_context(user_id, state)
        case_data = await generate_case_studies(
            tahlil_json=tahlil,
            konsepsiya_json=konsepsiya,
            mavzu=mavzu,
            daraja=daraja,
        )

    docx_path = build_case_study_docx(
        case_data=case_data,
        output_path=Path("generated_docs") / f"case_study_{user_id}.docx",
    )
    if callback.bot and chat_id:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(docx_path),
            caption="Case study (Real misollar) — .docx",
        )
    await callback.answer("DOCX tayyor")


async def _send_glossary_to_chat(
    bot: Any,
    chat_id: int,
    user_id: int,
    state: FSMContext,
) -> None:
    mavzu, tahlil, konsepsiya, _, _, _, daraja = await _get_or_resolve_context(user_id, state)
    if not mavzu and not tahlil and not konsepsiya:
        await state.set_state(ExtrasStates.waiting_topic)
        await state.update_data(pending_action="glossary")
        await bot.send_message(
            chat_id=chat_id,
            text="Glossariy tuzish uchun avval mavzuni kiriting (oxirgi tahlil bazada topilmadi):",
        )
        return

    await bot.send_message(
        chat_id=chat_id,
        text=f"«{mavzu}» mavzusi uchun 15–20 terminli glossariy tayyorlanmoqda...",
    )
    glossary_data = await generate_glossary(
        tahlil_json=tahlil,
        daraja=daraja,
        mavzu=mavzu,
    )
    await state.update_data(
        last_glossary=glossary_data,
        mavzu=glossary_data.get("mavzu") or mavzu,
    )

    lines = format_glossary_list_lines(glossary_data)
    chunk_size = 10
    for start_i in range(0, len(lines), chunk_size):
        chunk = lines[start_i : start_i + chunk_size]
        is_last = (start_i + chunk_size) >= len(lines)
        await bot.send_message(
            chat_id=chat_id,
            text="\n".join(chunk),
            reply_markup=glossary_docx_keyboard() if is_last else None,
        )


@router.callback_query(F.data == "extras:glossary")
async def cb_select_glossary(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    await callback.answer()
    if callback.bot and chat_id:
        await _send_glossary_to_chat(
            bot=callback.bot,
            chat_id=chat_id,
            user_id=user_id,
            state=state,
        )


@router.callback_query(F.data == "extras:glossary_docx")
async def cb_glossary_docx(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    data = await state.get_data()
    glossary_data = data.get("last_glossary")

    if not isinstance(glossary_data, dict):
        mavzu, tahlil, konsepsiya, _, _, _, daraja = await _get_or_resolve_context(user_id, state)
        glossary_data = await generate_glossary(
            tahlil_json=tahlil,
            daraja=daraja,
            mavzu=mavzu,
        )

    docx_path = build_glossary_docx(
        glossary_data=glossary_data,
        output_path=Path("generated_docs") / f"glossariy_{user_id}.docx",
    )
    if callback.bot and chat_id:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(docx_path),
            caption="Glossariy jadvali (Termin | Izoh | Misol) — .docx",
        )
    await callback.answer("DOCX tayyor")


async def _send_qa_page_to_chat(
    bot: Any,
    chat_id: int,
    user_id: int,
    state: FSMContext,
    toifa: str = "barchasi",
    page: int = 0,
    edit_message: Message | None = None,
) -> None:
    data = await state.get_data()
    qa_data = data.get("last_qa_session")
    mavzu, tahlil, konsepsiya, _, _, _, _ = await _get_or_resolve_context(user_id, state)

    if not isinstance(qa_data, dict):
        if not mavzu and not tahlil and not konsepsiya:
            await state.set_state(ExtrasStates.waiting_topic)
            await state.update_data(pending_action="qa")
            await bot.send_message(
                chat_id=chat_id,
                text="Komissiya savol-javoblarini tayyorlash uchun avval mavzuni kiriting:",
            )
            return

        await bot.send_message(
            chat_id=chat_id,
            text=f"«{mavzu}» mavzusi uchun 15 ta komissiya savol-javobi tayyorlanmoqda...",
        )
        qa_data = await generate_qa_session(
            tahlil_json=tahlil,
            konsepsiya_json=konsepsiya,
            mavzu=mavzu,
        )
        await state.update_data(last_qa_session=qa_data, mavzu=qa_data.get("mavzu") or mavzu)

    page_text, cur_page, total_pages = format_qa_page_text(qa_data, toifa=toifa, page=page)
    markup = qa_pagination_keyboard(
        current_page=cur_page,
        total_pages=total_pages,
        active_category=toifa,
    )

    if edit_message is not None:
        await edit_message.edit_text(page_text, reply_markup=markup)
    else:
        await bot.send_message(chat_id=chat_id, text=page_text, reply_markup=markup)


@router.callback_query(F.data == "extras:qa")
async def cb_select_qa(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    await callback.answer()
    if callback.bot and chat_id:
        await _send_qa_page_to_chat(
            bot=callback.bot,
            chat_id=chat_id,
            user_id=user_id,
            state=state,
            toifa="barchasi",
            page=0,
            edit_message=None,
        )


@router.callback_query(F.data.startswith("extras:qa_cat:") | F.data.startswith("extras:qa_page:"))
async def cb_qa_paginate(callback: CallbackQuery, state: FSMContext) -> None:
    parts = (callback.data or "").split(":")
    cat = parts[2] if len(parts) > 2 else "barchasi"
    try:
        pg = int(parts[3]) if len(parts) > 3 else 0
    except ValueError:
        pg = 0

    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    await callback.answer()
    if callback.bot and chat_id:
        await _send_qa_page_to_chat(
            bot=callback.bot,
            chat_id=chat_id,
            user_id=user_id,
            state=state,
            toifa=cat,
            page=pg,
            edit_message=callback.message,
        )


@router.callback_query(F.data == "extras:qa_docx")
async def cb_qa_docx(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    data = await state.get_data()
    qa_data = data.get("last_qa_session")

    if not isinstance(qa_data, dict):
        mavzu, tahlil, konsepsiya, _, _, _, _ = await _get_or_resolve_context(user_id, state)
        qa_data = await generate_qa_session(
            tahlil_json=tahlil,
            konsepsiya_json=konsepsiya,
            mavzu=mavzu,
        )

    docx_path = build_qa_docx(
        qa_data=qa_data,
        output_path=Path("generated_docs") / f"komissiya_qa_{user_id}.docx",
    )
    if callback.bot and chat_id:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(docx_path),
            caption="Komissiya savol-javoblari (15 ta Q&A) — .docx",
        )
    await callback.answer("DOCX tayyor")


async def _send_defense_speech_to_chat(
    bot: Any,
    chat_id: int,
    user_id: int,
    state: FSMContext,
) -> None:
    mavzu, tahlil, konsepsiya, slaydlar, muallif, muassasa, _ = await _get_or_resolve_context(
        user_id, state
    )
    if not mavzu and not tahlil and not konsepsiya:
        await state.set_state(ExtrasStates.waiting_topic)
        await state.update_data(pending_action="defense_speech")
        await bot.send_message(
            chat_id=chat_id,
            text="Himoya nutqi tayyorlash uchun avval mavzuni kiriting (oxirgi tahlil bazada topilmadi):",
        )
        return

    await bot.send_message(
        chat_id=chat_id,
        text=f"«{mavzu}» mavzusi uchun 3 daqiqalik himoya nutqi tayyorlanmoqda...",
    )
    speech_data = await generate_defense_speech(
        tahlil_json=tahlil,
        konsepsiya_json=konsepsiya,
        muallif=muallif,
        muassasa=muassasa,
        slaydlar_json=slaydlar,
        davomiylik_daqiqa=3.0,
        mavzu=mavzu,
    )
    await state.update_data(
        last_defense_speech=speech_data,
        mavzu=speech_data.get("mavzu") or mavzu,
    )

    sections = format_defense_speech_sections(speech_data)
    for idx, sec_text in enumerate(sections):
        is_last = idx == len(sections) - 1
        await bot.send_message(
            chat_id=chat_id,
            text=sec_text,
            reply_markup=defense_speech_docx_keyboard() if is_last else None,
        )


@router.callback_query(F.data == "extras:defense_speech")
async def cb_select_defense_speech(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    await callback.answer()
    if callback.bot and chat_id:
        await _send_defense_speech_to_chat(
            bot=callback.bot,
            chat_id=chat_id,
            user_id=user_id,
            state=state,
        )


@router.callback_query(F.data == "extras:speech_docx")
async def cb_defense_speech_docx(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    data = await state.get_data()
    speech_data = data.get("last_defense_speech")

    if not isinstance(speech_data, dict):
        mavzu, tahlil, konsepsiya, slaydlar, muallif, muassasa, _ = await _get_or_resolve_context(
            user_id, state
        )
        speech_data = await generate_defense_speech(
            tahlil_json=tahlil,
            konsepsiya_json=konsepsiya,
            muallif=muallif,
            muassasa=muassasa,
            slaydlar_json=slaydlar,
            davomiylik_daqiqa=3.0,
            mavzu=mavzu,
        )

    docx_path = build_defense_speech_docx(
        speech_data=speech_data,
        output_path=Path("generated_docs") / f"himoya_nutqi_{user_id}.docx",
    )
    if callback.bot and chat_id:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(docx_path),
            caption="Himoya nutqi (.docx)",
        )
    await callback.answer("DOCX tayyor")


@router.callback_query(F.data == "extras:video_script")
async def cb_select_video_script(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    mavzu, tahlil, konsepsiya, _, _, _, _ = await _get_or_resolve_context(user_id, state)
    if not mavzu and not tahlil and not konsepsiya:
        await state.set_state(ExtrasStates.waiting_topic)
        await state.update_data(pending_action="video_script")
        if callback.message:
            await callback.message.answer(
                "Video skript tuzish uchun avval mavzuni kiriting (oxirgi tahlil bazada topilmadi):"
            )
        await callback.answer()
        return

    if callback.message:
        await callback.message.answer(
            f"<b>Video skript</b> («{mavzu}»)\nDavomiylikni tanlang:",
            reply_markup=video_duration_keyboard(),
        )
    await callback.answer()


@router.message(ExtrasStates.waiting_topic)
async def handle_extras_topic_input(message: Message, state: FSMContext) -> None:
    topic = " ".join((message.text or "").strip().split())
    if len(topic) < 2:
        await message.answer("Mavzu juda qisqa. Iltimos, aniqroq mavzu kiriting:")
        return

    data = await state.get_data()
    pending = str(data.get("pending_action") or "menu")
    await state.update_data(mavzu=topic)
    await state.set_state(None)
    user_id = message.from_user.id if message.from_user else message.chat.id

    if pending == "video_script":
        await message.answer(
            f"Mavzu saqlandi: <b>{topic}</b>\nVideo skript davomiyligini tanlang:",
            reply_markup=video_duration_keyboard(),
        )
        return

    if pending == "defense_speech":
        await _send_defense_speech_to_chat(
            bot=message.bot,
            chat_id=message.chat.id,
            user_id=user_id,
            state=state,
        )
        return

    if pending == "qa":
        await _send_qa_page_to_chat(
            bot=message.bot,
            chat_id=message.chat.id,
            user_id=user_id,
            state=state,
            toifa="barchasi",
            page=0,
        )
        return

    if pending == "glossary":
        await _send_glossary_to_chat(
            bot=message.bot,
            chat_id=message.chat.id,
            user_id=user_id,
            state=state,
        )
        return

    if pending == "case_study":
        await _send_case_study_to_chat(
            bot=message.bot,
            chat_id=message.chat.id,
            user_id=user_id,
            state=state,
        )
        return

    if pending == "uzbekistan_analysis":
        await _send_uzbekistan_analysis_to_chat(
            bot=message.bot,
            chat_id=message.chat.id,
            user_id=user_id,
            state=state,
        )
        return

    if pending == "innovations":
        await _send_ideas_page_to_chat(
            bot=message.bot,
            chat_id=message.chat.id,
            user_id=user_id,
            state=state,
            page=0,
        )
        return

    if pending == "startup_analysis":
        budget = str(data.get("pending_budget") or "orta")
        await _send_startup_to_chat(
            bot=message.bot,
            chat_id=message.chat.id,
            user_id=user_id,
            state=state,
            budget=budget,
            allow_idea_mode=True,
        )
        return

    await message.answer(
        f"Mavzu saqlandi: <b>{topic}</b>\nQo'shimcha material turini tanlang:",
        reply_markup=extras_menu_keyboard(),
    )


async def _send_video_script_to_chat(
    bot: Any,
    chat_id: int,
    user_id: int,
    state: FSMContext,
    duration: int,
    send_docx_now: bool = False,
) -> None:
    mavzu, tahlil, konsepsiya, _, _, _, _ = await _get_or_resolve_context(user_id, state)
    if not mavzu and not tahlil and not konsepsiya:
        await state.set_state(ExtrasStates.waiting_topic)
        await state.update_data(pending_action="video_script", pending_duration=duration)
        await bot.send_message(chat_id=chat_id, text="Avval mavzuni kiriting:")
        return

    await bot.send_message(
        chat_id=chat_id,
        text=f"«{mavzu}» mavzusi uchun {duration} soniyalik video skript tayyorlanmoqda...",
    )
    script_data = await generate_video_script(
        tahlil_json=tahlil,
        konsepsiya_json=konsepsiya,
        davomiylik=duration,
        mavzu=mavzu,
    )
    await state.update_data(last_video_script=script_data, mavzu=script_data.get("mavzu") or mavzu)

    lines = format_video_script_lines(script_data)
    chunk_size = 20
    for start_i in range(0, len(lines), chunk_size):
        chunk = lines[start_i : start_i + chunk_size]
        is_last = (start_i + chunk_size) >= len(lines)
        await bot.send_message(
            chat_id=chat_id,
            text="\n".join(chunk),
            reply_markup=video_script_docx_keyboard(duration=duration) if is_last else None,
        )

    if send_docx_now:
        docx_path = build_video_script_docx(
            script_data=script_data,
            output_path=Path("generated_docs") / f"video_skript_{user_id}_{duration}s.docx",
        )
        await bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(docx_path),
            caption=f"Video skript jadvali ({duration} s) — .docx",
        )


@router.callback_query(F.data.startswith("extras:vid_dur:"))
async def cb_video_duration_selected(callback: CallbackQuery, state: FSMContext) -> None:
    raw_dur = (callback.data or "").split(":")[-1]
    try:
        dur = int(raw_dur)
    except ValueError:
        dur = 60

    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    await callback.answer()
    if callback.bot and chat_id:
        await _send_video_script_to_chat(
            bot=callback.bot,
            chat_id=chat_id,
            user_id=user_id,
            state=state,
            duration=dur,
            send_docx_now=False,
        )


@router.callback_query(F.data.startswith("extras:vid_docx:"))
async def cb_video_script_docx(callback: CallbackQuery, state: FSMContext) -> None:
    raw_dur = (callback.data or "").split(":")[-1]
    try:
        dur = int(raw_dur)
    except ValueError:
        dur = 60

    user_id = callback.from_user.id if callback.from_user else 0
    chat_id = callback.message.chat.id if callback.message else user_id
    data = await state.get_data()
    script_data = data.get("last_video_script")

    if not isinstance(script_data, dict):
        mavzu, tahlil, konsepsiya, _, _, _, _ = await _get_or_resolve_context(user_id, state)
        script_data = await generate_video_script(
            tahlil_json=tahlil,
            konsepsiya_json=konsepsiya,
            davomiylik=dur,
            mavzu=mavzu,
        )

    docx_path = build_video_script_docx(
        script_data=script_data,
        output_path=Path("generated_docs") / f"video_skript_{user_id}_{dur}s.docx",
    )
    if callback.bot and chat_id:
        await callback.bot.send_document(
            chat_id=chat_id,
            document=FSInputFile(docx_path),
            caption=f"Video skript ({dur} soniya) — jadval (.docx)",
        )
    await callback.answer("DOCX tayyor")


@router.callback_query(F.data.startswith("extras:"))
async def cb_extras_placeholder(callback: CallbackQuery, state: FSMContext) -> None:
    action = (callback.data or "").removeprefix("extras:")
    if (
        action
        in (
            "video_script",
            "defense_speech",
            "speech_docx",
            "qa",
            "qa_docx",
            "glossary",
            "glossary_docx",
            "case_study",
            "case_study_docx",
            "uzbekistan_analysis",
            "uz_analysis_docx",
            "innovations",
            "ideas_docx",
            "startup_analysis",
            "startup_docx",
            "back_menu",
        )
        or action.startswith(("vid_dur:", "vid_docx:", "qa_cat:", "qa_page:", "ideas_page:", "startup_b:", "startup_idea:"))
    ):
        return

    user_id = callback.from_user.id if callback.from_user else 0
    mavzu, tahlil, konsepsiya, _, _, _, _ = await _get_or_resolve_context(user_id, state)
    if not mavzu and not tahlil and not konsepsiya:
        await state.set_state(ExtrasStates.waiting_topic)
        await state.update_data(pending_action=action)
        if callback.message:
            await callback.message.answer(
                "Ushbu bo'lim uchun avval mavzuni kiriting (oxirgi tahlil bazada topilmadi):"
            )
        await callback.answer()
        return

    label_map = dict(EXTRAS_ITEMS)
    title = label_map.get(action, action)
    if callback.message:
        await callback.message.answer(
            f"<b>{title}</b> («{mavzu or 'Faol loyiha'}») bo'limi menyuga ulandi. Keyingi bosqichda generatori qo'shiladi."
        )
    await callback.answer()

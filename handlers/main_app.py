"""
handlers/main_app.py — /start, /menu, bekor qilish va asosiy menyu tugmalari:
taqdimot (klassik/3D), krossvord, infografika, insho, o'qituvchilar/qo'shimcha,
mening fayllarim, balans, bepul olish, sozlamalar.

Quiz -> handlers/quiz.py, hujjatlar -> handlers/documents.py,
extras -> handlers/extras.py, pro/anim/video -> presentation/* routerlari.
"""
from __future__ import annotations

import asyncio
import html
import inspect
import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import database as db
from handlers.quiz import abort_session
from keyboards import (
    ALL_MENU_BUTTONS,
    BTN_3D_SLIDE,
    BTN_ANIM_OUTRO,
    BTN_BALANCE,
    BTN_CROSSWORD,
    BTN_FREE_GET,
    BTN_INFOGRAPHIC,
    BTN_INSHO,
    BTN_MY_FILES,
    BTN_OTHER_TOOLS,
    BTN_PRO_SLIDE,
    BTN_QUIZ,
    BTN_SETTINGS,
    BTN_SLIDE,
    BTN_TEACHERS,
    BTN_VIDEO_LESSON,
    back_keyboard,
    balance_keyboard,
    design_keyboard,
    extras_menu_keyboard,
    main_menu_keyboard,
    slide_count_keyboard,
)

log = logging.getLogger(__name__)
router = Router(name="main_app")

OUT_DIR = Path("generated_docs")

# Holat (FSM) handlerlari menyu tugmalarini va /buyruqlarni mavzu deb olib qo'ymasin
_MENU_TEXTS = set(ALL_MENU_BUTTONS) | {BTN_SLIDE, BTN_QUIZ}
NOT_MENU = ~F.text.in_(_MENU_TEXTS) & ~F.text.startswith("/")

CANCEL_TEXTS = {"⬅️ Orqaga", "🏠 Asosiy menyu", "Bekor qilish", "❌ Bekor qilish"}


class MainAppStates(StatesGroup):
    slide_topic = State()
    slide_count = State()
    slide_design = State()
    crossword_topic = State()
    infographic_topic = State()
    essay_topic = State()


# ======================================================================
# Yordamchilar
# ======================================================================

def esc(value: Any) -> str:
    return html.escape(str(value), quote=False)


def _invoke(fn: Any, positional: tuple, kwargs: dict[str, Any]) -> Any:
    """fn ni imzosiga moslab chaqiradi: mos nomli kwargs bo'lsa shular, bo'lmasa positional."""
    sig = inspect.signature(fn)
    params = sig.parameters
    var_kw = any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values())
    kw = dict(kwargs) if var_kw else {k: v for k, v in kwargs.items() if k in params}
    if kw:
        try:
            sig.bind(**kw)
            return fn(**kw)
        except TypeError:
            if not positional:
                raise
    if positional:
        return fn(*positional)
    return fn(**kw)


async def call_flex(fn: Any, positional: tuple = (), *, threaded: bool = False, **kwargs: Any) -> Any:
    """Sync/async funksiyani imzosiga moslab chaqiradi. threaded=True -> og'ir sync ishlar uchun."""
    if threaded:
        res = await asyncio.to_thread(_invoke, fn, positional, kwargs)
    else:
        res = _invoke(fn, positional, kwargs)
    if inspect.isawaitable(res):
        res = await res
    return res


async def _safe_edit(message: Message, text: str, **kw: Any) -> None:
    try:
        await message.edit_text(text, **kw)
    except TelegramAPIError as exc:
        log.debug("edit_text o'tkazildi: %s", exc)


def _parse_ref(args: str | None, user_id: int) -> int | None:
    if args and args.startswith("ref_") and args[4:].isdigit():
        ref = int(args[4:])
        return ref if ref != user_id else None
    return None


_REF_PARAMS = ("referrer_id", "ref_id", "referred_by", "referrer", "invited_by")
_REF_FUNCS = ("register_referral", "add_referral", "apply_referral", "set_referrer")


async def _ensure_user(message: Message, ref_id: int | None = None) -> Any:
    """Foydalanuvchini ro'yxatga oladi; referal bo'lsa hisobga oladi."""
    u = message.from_user
    if not u:
        return {}

    fn = db.get_or_create_user
    params = inspect.signature(fn).parameters
    ref_supported = any(p in params for p in _REF_PARAMS)

    res = await call_flex(
        fn,
        (u.id,),
        user_id=u.id,
        telegram_id=u.id,
        tg_id=u.id,
        username=u.username,
        full_name=u.full_name,
        first_name=u.first_name,
        referrer_id=ref_id,
        ref_id=ref_id,
        referred_by=ref_id,
        referrer=ref_id,
        invited_by=ref_id,
    )

    if ref_id and not ref_supported:
        for name in _REF_FUNCS:
            ref_fn = getattr(db, name, None)
            if ref_fn is None:
                continue
            try:
                await call_flex(
                    ref_fn, (u.id, ref_id),
                    user_id=u.id, new_user_id=u.id, referred_id=u.id, invited_id=u.id,
                    referrer_id=ref_id, ref_id=ref_id, inviter_id=ref_id,
                )
                log.info("Referal hisobga olindi: %s -> %s (%s)", ref_id, u.id, name)
            except Exception:  # noqa: BLE001
                log.exception("Referalni hisobga olishda xato (%s)", name)
            break
        else:
            log.warning("Referal berilgan (%s), lekin database.py da mos funksiya topilmadi", ref_id)
    return res


async def _balance(user_id: int, user: Any = None) -> Any:
    try:
        return await db.get_balance(user_id)
    except Exception:  # noqa: BLE001
        log.exception("get_balance xatosi")
        if isinstance(user, dict):
            return user.get("balance", 0)
        return 0


async def _record_file(user_id: int, file_path: str | Path, file_type: str, title: str) -> None:
    p = Path(file_path)
    try:
        await call_flex(
            db.add_file,
            (user_id, str(p), file_type, title),
            user_id=user_id,
            file_path=str(p),
            path=str(p),
            file_name=p.name,
            filename=p.name,
            file_type=file_type,
            doc_type=file_type,
            title=title,
            mavzu=title,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("add_file xatosi: %s", exc, exc_info=True)


def _safe_name(text: str, default: str = "fayl") -> str:
    return ("".join(c if c.isalnum() or c in " _-" else "_" for c in text)[:40].strip()) or default


def _3d_style_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🌌 Iso Neon 3D", callback_data="s3d:iso_neon"),
                InlineKeyboardButton(text="💎 Glassmorphism 3D", callback_data="s3d:glass_pro"),
            ],
            [
                InlineKeyboardButton(text="🏛 Royal Dark 3D", callback_data="s3d:royal_dark"),
                InlineKeyboardButton(text="☀️ Clean Studio 3D", callback_data="s3d:clean_studio"),
            ],
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="sc:cancel")],
        ]
    )


def _settings_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🇺🇿 O'zbek tili (Faol)", callback_data="cfg:lang_uz"),
                InlineKeyboardButton(text="📊 Statistika", callback_data="cfg:stats"),
            ],
            [
                InlineKeyboardButton(text="📖 Qo'llanma", callback_data="cfg:guide"),
                InlineKeyboardButton(text="🆘 Yordam / Aloqa", callback_data="cfg:help"),
            ],
            [InlineKeyboardButton(text="🏠 Asosiy menyu", callback_data="cfg:home")],
        ]
    )


def _welcome_text(name: str, balance: Any) -> str:
    return (
        f"👋 <b>Assalomu alaykum, {esc(name)}!</b>\n"
        "Men akademik va ijodiy ishlaringiz uchun AI yordamchiman.\n\n"
        f"💳 Balansingiz: <b>{esc(balance)} kredit</b>\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "🎞 <b>Taqdimotlar</b>\n"
        "PPTX • 3D • Pro • Video dars\n\n"
        "🎓 <b>Ilmiy va akademik ishlar</b>\n"
        "Referat • Kurs ishi • Diplom ishi • Mustaqil ish • Maqola • Tezis\n\n"
        "🧩 <b>Interaktiv va vizual vositalar</b>\n"
        "Quiz/Test • Krossvord • Infografika • Insho\n\n"
        "👤 <b>Kabinet va bepul bonuslar</b>\n"
        "Fayllarim • Balans • Kunlik bonus • Referal\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Kerakli bo'limni pastdagi menyudan tanlang 👇"
    )


# ======================================================================
# /start, /menu, bekor qilish  (BU HANDLERLAR BIRINCHI TURISHI KERAK)
# ======================================================================

@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext) -> None:
    await state.clear()
    if message.from_user:
        await abort_session(message.bot, message.from_user.id)
    ref_id = _parse_ref(command.args, message.from_user.id) if message.from_user else None
    user = await _ensure_user(message, ref_id)
    bal = await _balance(message.from_user.id, user) if message.from_user else 0
    name = message.from_user.first_name if message.from_user else "Foydalanuvchi"
    await message.answer(_welcome_text(name, bal), reply_markup=main_menu_keyboard(), parse_mode="HTML")


@router.message(Command("menu"))
@router.message(F.text.in_(CANCEL_TEXTS))
async def cmd_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("📋 <b>Asosiy menyu</b>", reply_markup=main_menu_keyboard(), parse_mode="HTML")


# ======================================================================
# SLAYD va 3D SLAYD
# ======================================================================

@router.message(F.text.in_({BTN_SLIDE, BTN_3D_SLIDE}))
async def start_slides_flow(message: Message, state: FSMContext) -> None:
    await state.clear()
    await _ensure_user(message)
    is_3d = message.text == BTN_3D_SLIDE
    await state.update_data(is_3d=is_3d)
    await state.set_state(MainAppStates.slide_topic)
    label = "🧊 <b>3D Taqdimot (PPTX)</b>" if is_3d else "📊 <b>Klassik Taqdimot (PPTX)</b>"
    await message.answer(
        f"{label}\n\nTaqdimot mavzusini yuboring:\n"
        "<i>Masalan: Tijorat banklarida kredit portfelini boshqarish</i>",
        reply_markup=back_keyboard(),
        parse_mode="HTML",
    )


@router.message(StateFilter(MainAppStates.slide_topic), F.text, NOT_MENU)
async def on_slide_topic(message: Message, state: FSMContext) -> None:
    topic = (message.text or "").strip()
    if len(topic) < 3:
        await message.answer("Iltimos, mavzuni to'liqroq yozing (kamida 3 ta belgi):")
        return
    await state.update_data(topic=topic)
    await state.set_state(MainAppStates.slide_count)
    await message.answer(
        f"📌 Mavzu: <b>{esc(topic)}</b>\n\nSlaydlar sonini tanlang:",
        reply_markup=slide_count_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data.in_({"sc:cancel", "design:cancel"}))
async def on_slide_cancel(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _safe_edit(call.message, "❌ Taqdimot yaratish bekor qilindi.")
    await call.message.answer("Asosiy menyu:", reply_markup=main_menu_keyboard())
    await call.answer()


@router.callback_query(F.data == "design:back_sc")
async def on_back_slide_count(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(MainAppStates.slide_count)
    await _safe_edit(call.message, "Slaydlar sonini qayta tanlang:", reply_markup=slide_count_keyboard())
    await call.answer()


@router.callback_query(F.data.startswith("sc:"))
async def on_slide_count_selected(call: CallbackQuery, state: FSMContext) -> None:
    raw = call.data.split(":", 1)[1]
    if not raw.isdigit():
        await call.answer()
        return
    count = int(raw)
    data = await state.get_data()
    if not data.get("topic"):
        await state.clear()
        await call.answer("Sessiya tugagan, qaytadan boshlang.", show_alert=True)
        return
    await state.update_data(slide_count=count)
    await state.set_state(MainAppStates.slide_design)
    if data.get("is_3d"):
        await _safe_edit(
            call.message,
            f"📑 Slaydlar soni: <b>{count} ta</b>\n\n3D dizayn uslubini tanlang:",
            reply_markup=_3d_style_keyboard(),
            parse_mode="HTML",
        )
    else:
        await _safe_edit(
            call.message,
            f"📑 Slaydlar soni: <b>{count} ta</b>\n\nDizayn shablonini tanlang:",
            reply_markup=design_keyboard(),
            parse_mode="HTML",
        )
    await call.answer()


@router.callback_query(F.data.startswith("design:") | F.data.startswith("s3d:"))
async def on_slide_design_and_build(call: CallbackQuery, state: FSMContext) -> None:
    prefix, style_key = call.data.split(":", 1)
    data = await state.get_data()
    topic = data.get("topic")
    count = int(data.get("slide_count", 7))
    is_3d = prefix == "s3d"

    if not topic:
        await state.clear()
        await call.answer("Sessiya tugagan, qaytadan boshlang.", show_alert=True)
        return

    await state.clear()
    await call.answer()
    status_msg = await call.message.edit_text(
        "⏳ <b>Taqdimot tayyorlanmoqda...</b>\n"
        f"📌 Mavzu: {esc(topic)}\n"
        f"📑 Hajmi: {count} slayd | Uslub: <code>{esc(style_key)}</code>\n\n"
        "<i>AI matn va vizual slaydlar tuzmoqda (15-30 soniya)...</i>",
        parse_mode="HTML",
    )

    try:
        from ai.text_generator import generate_slides

        slides_data = await call_flex(
            generate_slides,
            (topic, count),
            mavzu=topic,
            topic=topic,
            slayd_soni=count,
            slide_count=count,
            count=count,
            daraja="oliy",
            til="uz",
        )

        OUT_DIR.mkdir(parents=True, exist_ok=True)
        out_path = OUT_DIR / f"{_safe_name(topic, 'taqdimot')}_{uuid.uuid4().hex[:6]}.pptx"

        if is_3d:
            from presentation.pptx_3d import build_3d_pptx

            await call_flex(
                build_3d_pptx,
                (slides_data, str(out_path), style_key),
                threaded=True,
                slides_data=slides_data,
                slides=slides_data,
                output_path=str(out_path),
                out_path=str(out_path),
                style=style_key,
                style_key=style_key,
                theme=style_key,
                mavzu=topic,
                topic=topic,
            )
        else:
            from presentation.pptx_generator import build_pptx

            await call_flex(
                build_pptx,
                (slides_data, str(out_path)),
                threaded=True,
                slides_data=slides_data,
                slides=slides_data,
                output_path=str(out_path),
                out_path=str(out_path),
                mavzu=topic,
                topic=topic,
                design=style_key,
                style_key=style_key,
                theme=style_key,
            )

        await _record_file(call.from_user.id, out_path, "3d_slide" if is_3d else "slide", topic)
        try:
            await status_msg.delete()
        except TelegramAPIError:
            pass
        await call.message.answer_document(
            FSInputFile(str(out_path)),
            caption=f"✅ <b>Taqdimot tayyor!</b>\n📌 Mavzu: {esc(topic)}\n📑 Slaydlar: {count} ta",
            reply_markup=main_menu_keyboard(),
            parse_mode="HTML",
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("Slide generation failed")
        await _safe_edit(
            status_msg,
            f"❌ Taqdimot yaratishda xatolik yuz berdi:\n<code>{esc(exc)}</code>",
            parse_mode="HTML",
        )


# ======================================================================
# PRO SLAYD / ANIMATSIYALI YAKUN / VIDEO DARS (presentation/* ga ko'prik)
# ======================================================================

@router.message(F.text == BTN_PRO_SLIDE)
async def bridge_pro_slide(message: Message, state: FSMContext) -> None:
    await state.clear()
    from presentation.pro_slide import start_pro_slide

    await start_pro_slide(message, state)


@router.message(F.text == BTN_ANIM_OUTRO)
async def bridge_anim_outro(message: Message, state: FSMContext) -> None:
    await state.clear()
    from presentation.animated_outro import start_anim_outro

    await start_anim_outro(message, state)


@router.message(F.text == BTN_VIDEO_LESSON)
async def bridge_video_lesson(message: Message, state: FSMContext) -> None:
    await state.clear()
    from presentation.video_lesson import start_video_lesson

    await start_video_lesson(message, state)


# ======================================================================
# KROSSVORD
# ======================================================================

@router.message(F.text == BTN_CROSSWORD)
async def start_crossword_flow(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(MainAppStates.crossword_topic)
    await message.answer(
        "🧩 <b>AI Krossvord (.docx)</b>\n\nKrossvord mavzusini yuboring:\n"
        "<i>Masalan: Bank tizimi va pul-kredit siyosati</i>",
        reply_markup=back_keyboard(),
        parse_mode="HTML",
    )


@router.message(StateFilter(MainAppStates.crossword_topic), F.text, NOT_MENU)
async def build_crossword_flow(message: Message, state: FSMContext) -> None:
    topic = (message.text or "").strip()
    if len(topic) < 3:
        await message.answer("Mavzuni aniqroq kiriting:")
        return
    await state.clear()
    wait = await message.answer("⏳ <b>Krossvord to'ri va savollar tuzilmoqda...</b>", parse_mode="HTML")
    try:
        from ai.crossword_generator import generate_crossword_words
        from crossword.render import build_crossword_docx

        words = await call_flex(
            generate_crossword_words, (topic, 12),
            mavzu=topic, topic=topic, count=12, word_count=12,
        )
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        out_path = OUT_DIR / f"krossvord_{uuid.uuid4().hex[:6]}.docx"
        res = await call_flex(
            build_crossword_docx, (words, str(out_path)), threaded=True,
            words=words, entries=words, items=words,
            mavzu=topic, topic=topic, title=topic,
            output_path=str(out_path), out_path=str(out_path),
        )
        final = Path(str(res)) if res and Path(str(res)).exists() else out_path
        await _record_file(message.from_user.id, final, "crossword", topic)
        try:
            await wait.delete()
        except TelegramAPIError:
            pass
        await message.answer_document(
            FSInputFile(str(final)),
            caption=f"✅ <b>Krossvord tayyor!</b>\n📌 Mavzu: {esc(topic)}",
            reply_markup=main_menu_keyboard(),
            parse_mode="HTML",
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("Crossword error")
        await _safe_edit(wait, f"❌ Krossvord xatoligi:\n<code>{esc(exc)}</code>", parse_mode="HTML")


# ======================================================================
# INFOGRAFIKA
# ======================================================================

@router.message(F.text == BTN_INFOGRAPHIC)
async def start_infographic_flow(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(MainAppStates.infographic_topic)
    await message.answer(
        "📈 <b>AI Infografika (PNG)</b>\n\nInfografika mavzusini yuboring:",
        reply_markup=back_keyboard(),
        parse_mode="HTML",
    )


@router.message(StateFilter(MainAppStates.infographic_topic), F.text, NOT_MENU)
async def build_infographic_flow(message: Message, state: FSMContext) -> None:
    topic = (message.text or "").strip()
    if len(topic) < 3:
        await message.answer("Mavzuni aniqroq kiriting:")
        return
    await state.clear()
    wait = await message.answer(
        "⏳ <b>Infografika ma'lumotlari va dizayni chizilmoqda...</b>", parse_mode="HTML"
    )
    try:
        import infographic.render as info_render
        from ai.infographic_generator import generate_infographic_content

        content = await call_flex(generate_infographic_content, (topic,), mavzu=topic, topic=topic)

        render_fn = getattr(info_render, "render_infographic", None) or getattr(
            info_render, "build_infographic", None
        )
        if render_fn is None:
            for name, obj in inspect.getmembers(info_render, inspect.isfunction):
                if obj.__module__ == info_render.__name__ and ("infographic" in name or "render" in name):
                    render_fn = obj
                    break
        if render_fn is None:
            raise RuntimeError("infographic/render.py da render funksiyasi topilmadi")

        OUT_DIR.mkdir(parents=True, exist_ok=True)
        out_path = OUT_DIR / f"infografika_{uuid.uuid4().hex[:6]}.png"
        res = await call_flex(
            render_fn, (content, str(out_path)), threaded=True,
            content=content, data=content, infographic=content,
            mavzu=topic, topic=topic, title=topic,
            output_path=str(out_path), out_path=str(out_path), path=str(out_path),
        )
        final = Path(str(res)) if res and Path(str(res)).exists() else out_path
        await _record_file(message.from_user.id, final, "infographic", topic)
        try:
            await wait.delete()
        except TelegramAPIError:
            pass
        await message.answer_document(
            FSInputFile(str(final)),
            caption=f"✅ <b>Infografika tayyor!</b>\n📌 Mavzu: {esc(topic)}",
            reply_markup=main_menu_keyboard(),
            parse_mode="HTML",
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("Infographic error")
        await _safe_edit(wait, f"❌ Infografika xatoligi:\n<code>{esc(exc)}</code>", parse_mode="HTML")


# ======================================================================
# INSHO
# ======================================================================

@router.message(F.text == BTN_INSHO)
async def start_essay_flow(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(MainAppStates.essay_topic)
    await message.answer(
        "✍️ <b>AI Insho Yaratish (.docx)</b>\n\nInsho mavzusini yuboring:",
        reply_markup=back_keyboard(),
        parse_mode="HTML",
    )


@router.message(StateFilter(MainAppStates.essay_topic), F.text, NOT_MENU)
async def build_essay_flow(message: Message, state: FSMContext) -> None:
    topic = (message.text or "").strip()
    if len(topic) < 3:
        await message.answer("Insho mavzusini to'liqroq yozing:")
        return
    await state.clear()
    wait = await message.answer("⏳ <b>Insho matni va Word hujjati tayyorlanmoqda...</b>", parse_mode="HTML")
    try:
        from ai.essay_generator import build_essay_docx, generate_essay

        essay_data = await call_flex(generate_essay, (topic,), mavzu=topic, topic=topic, til="uz")
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        out_path = OUT_DIR / f"insho_{uuid.uuid4().hex[:6]}.docx"
        res = await call_flex(
            build_essay_docx, (essay_data, out_path), threaded=True,
            essay_data=essay_data, data=essay_data, essay=essay_data,
            output_path=out_path, out_path=out_path, path=out_path,
        )
        final = Path(str(res)) if res and Path(str(res)).exists() else out_path
        await _record_file(message.from_user.id, final, "essay", topic)
        try:
            await wait.delete()
        except TelegramAPIError:
            pass
        await message.answer_document(
            FSInputFile(str(final)),
            caption=f"✅ <b>Insho tayyor!</b>\n📌 Mavzu: {esc(topic)}",
            reply_markup=main_menu_keyboard(),
            parse_mode="HTML",
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("Essay error")
        await _safe_edit(wait, f"❌ Insho xatoligi:\n<code>{esc(exc)}</code>", parse_mode="HTML")


# ======================================================================
# O'QITUVCHILAR / BOSHQA VOSITALAR  (callbacklar handlers/extras.py da)
# ======================================================================

@router.message(F.text.in_({BTN_TEACHERS, BTN_OTHER_TOOLS}))
async def open_extras_and_teachers(message: Message, state: FSMContext) -> None:
    await state.clear()
    title = (
        "👩‍🏫 <b>O'qituvchilar va talabalar uchun akademik vositalar:</b>"
        if message.text == BTN_TEACHERS
        else "🧰 <b>Qo'shimcha AI ilovalar va tahlil vositalari:</b>"
    )
    await message.answer(
        f"{title}\n\nKerakli bo'limni tanlang 👇",
        reply_markup=extras_menu_keyboard(),
        parse_mode="HTML",
    )


# ======================================================================
# MENING FAYLLARIM / BALANS / BEPUL OLISH / SOZLAMALAR
# ======================================================================

@router.message(F.text == BTN_MY_FILES)
async def show_my_files(message: Message) -> None:
    if not message.from_user:
        return
    try:
        files = await call_flex(db.list_files, (message.from_user.id,),
                                user_id=message.from_user.id, limit=10)
    except Exception:  # noqa: BLE001
        log.exception("list_files xatosi")
        files = []

    if not files:
        await message.answer(
            "📂 <b>Mening fayllarim</b>\n\nHozircha saqlangan fayllar yo'q. "
            "Menyudan slayd yoki hujjat yarating — barchasi shu yerda saqlanadi.",
            parse_mode="HTML",
        )
        return

    lines = ["📂 <b>Oxirgi yaratilgan fayllaringiz:</b>\n"]
    for idx, f in enumerate(list(files)[:10], 1):
        if isinstance(f, dict):
            name = f.get("title") or f.get("mavzu") or f.get("file_name") or "Hujjat"
            ftype = f.get("file_type") or f.get("doc_type") or ""
            lines.append(f"{idx}. <b>{esc(name)}</b> <i>({esc(ftype)})</i>")
        else:
            lines.append(f"{idx}. {esc(f)}")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(F.text == BTN_BALANCE)
async def show_balance(message: Message) -> None:
    if not message.from_user:
        return
    user = await _ensure_user(message)
    bal = await _balance(message.from_user.id, user)
    ref_count: Any = 0
    try:
        stats = await db.get_referral_stats(message.from_user.id)
        if isinstance(stats, dict):
            ref_count = stats.get("count") or stats.get("referrals") or stats.get("total") or 0
        elif isinstance(stats, (int, float)):
            ref_count = int(stats)
    except Exception:  # noqa: BLE001
        log.exception("get_referral_stats xatosi")

    await message.answer(
        "💳 <b>Shaxsiy hisob va balans</b>\n\n"
        f"🆔 ID: <code>{message.from_user.id}</code>\n"
        f"💰 Balans: <b>{esc(bal)} kredit</b>\n"
        f"👥 Taklif qilingan do'stlar: <b>{esc(ref_count)} nafar</b>",
        reply_markup=balance_keyboard(),
        parse_mode="HTML",
    )


@router.message(F.text == BTN_FREE_GET)
async def claim_free_credit(message: Message) -> None:
    if not message.from_user:
        return
    await _ensure_user(message)
    me = await message.bot.get_me()
    ref_link = f"https://t.me/{me.username}?start=ref_{message.from_user.id}"
    try:
        res = await db.claim_daily_free_credit(message.from_user.id)
        if isinstance(res, dict):
            ok = bool(res.get("claimed") or res.get("success") or res.get("ok"))
            amount = res.get("amount", 1)
        else:
            ok, amount = bool(res), 1
        msg = (
            f"🎁 <b>Kunlik bepul bonus berildi!</b> (+{esc(amount)} kredit)"
            if ok
            else "⏳ Bugungi kunlik bepul bonusni allaqachon olgansiz. Keyingisi 24 soatdan keyin."
        )
    except Exception:  # noqa: BLE001
        log.exception("claim_daily_free_credit xatosi")
        msg = "⚠️ Kunlik bonusni hozir berib bo'lmadi. Keyinroq urinib ko'ring."

    bal = await _balance(message.from_user.id)
    await message.answer(
        f"{msg}\n\n"
        f"💰 Joriy balans: <b>{esc(bal)} kredit</b>\n"
        "🔗 Do'stlarni taklif qilish havolangiz (har bir do'st uchun bonus):\n"
        f"<code>{ref_link}</code>",
        parse_mode="HTML",
    )


@router.message(F.text == BTN_SETTINGS)
async def open_settings(message: Message) -> None:
    uid = message.from_user.id if message.from_user else 0
    await message.answer(
        "⚙️ <b>Bot sozlamalari</b>\n\n"
        f"🆔 Foydalanuvchi ID: <code>{uid}</code>\n"
        "🌐 Interfeys tili: <b>O'zbekcha</b>\n"
        "📄 Hujjat formatlari: <b>PPTX, DOCX, PNG</b>\n"
        "⚡ Holati: <b>Barcha AI modullar faol</b>",
        reply_markup=_settings_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("cfg:"))
async def on_settings_callback(call: CallbackQuery, state: FSMContext) -> None:
    action = call.data.split(":", 1)[1]

    if action == "lang_uz":
        await call.answer("✅ O'zbek tili faol!", show_alert=True)

    elif action == "stats":
        try:
            st = await db.get_stats()
        except Exception:  # noqa: BLE001
            log.exception("get_stats xatosi")
            st = {}
        users_cnt = files_cnt = "—"
        if isinstance(st, dict):
            users_cnt = st.get("users") or st.get("total_users") or "—"
            files_cnt = st.get("files") or st.get("total_files") or "—"
        await _safe_edit(
            call.message,
            "📊 <b>Platforma statistikasi</b>\n\n"
            f"👥 Jami foydalanuvchilar: <b>{esc(users_cnt)}</b>\n"
            f"📁 Yaratilgan fayllar: <b>{esc(files_cnt)}</b>\n"
            f"🕒 Server vaqti: <code>{datetime.now().strftime('%Y-%m-%d %H:%M')}</code>",
            reply_markup=_settings_keyboard(),
            parse_mode="HTML",
        )
        await call.answer()

    elif action == "guide":
        await _safe_edit(
            call.message,
            "📖 <b>Foydalanish qo'llanmasi</b>\n\n"
            "1️⃣ <b>Slayd / 3D / Pro slayd</b> — mavzu kiriting, slayd soni va dizaynni tanlang.\n"
            "2️⃣ <b>Referat / Mustaqil ish / Kurs ishi / Diplom ishi / Maqola / Tezis</b> — "
            "to'liq rasmiylashtirilgan .docx hujjat.\n"
            "3️⃣ <b>Quiz / Test</b> — 20 ta savol (.docx kalit) + Telegram interaktiv test.\n"
            "4️⃣ <b>Krossvord / Infografika / Insho / Video dars</b> — tayyor o'quv materiallari.\n"
            "5️⃣ Istalgan paytda /menu — asosiy menyuga qaytish.",
            reply_markup=_settings_keyboard(),
            parse_mode="HTML",
        )
        await call.answer()

    elif action == "help":
        await _safe_edit(
            call.message,
            "🆘 <b>Yordam / Aloqa</b>\n\n"
            "Muammo bo'lsa, xatoning skrinshotini va qilgan amalingizni adminga yuboring.\n"
            "Bosh menyuga qaytish: /menu",
            reply_markup=_settings_keyboard(),
            parse_mode="HTML",
        )
        await call.answer()

    elif action == "home":
        await state.clear()
        try:
            await call.message.delete()
        except TelegramAPIError:
            pass
        await call.message.answer("🏠 Asosiy menyu:", reply_markup=main_menu_keyboard())
        await call.answer()

    else:
        await call.answer()
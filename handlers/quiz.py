"""
handlers/quiz.py — Quiz/Test yaratish:
  1) mavzu so'raladi -> Gemini 20 ta savol tuzadi -> .docx yuboriladi
  2) Telegram quiz pollari ketma-ket (1..20) yuboriladi, har javobdan keyin keyingisi
  3) yakunda umumiy ball va xato savollar ko'rsatiladi

Bu faylda /start handleri YO'Q (u faqat handlers/main_app.py da).
"""
from __future__ import annotations

import asyncio
import html
import logging
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import FSInputFile, Message, PollAnswer

from ai.quiz_generator import build_quiz_docx, generate_quiz
from keyboards import ALL_MENU_BUTTONS, BTN_QUIZ, BTN_SLIDE, back_keyboard, main_menu_keyboard

log = logging.getLogger(__name__)
router = Router(name="quiz")

SESSION_TTL = 30 * 60        # javob bermasa, 30 daqiqadan keyin sessiya yopiladi
QUESTION_COUNT = 20

# Menyu tugmalari va /buyruqlar mavzu sifatida qabul qilinmasin
_MENU_TEXTS = set(ALL_MENU_BUTTONS) | {BTN_SLIDE, BTN_QUIZ}
NOT_MENU = ~F.text.in_(_MENU_TEXTS) & ~F.text.startswith("/")


class QuizCreateStates(StatesGroup):
    waiting_topic = State()


# ======================================================================
# Sessiya
# ======================================================================

@dataclass
class QuizSession:
    user_id: int
    chat_id: int
    topic: str
    questions: list[dict[str, Any]]
    index: int = 0                       # keyingi yuboriladigan savol
    score: int = 0
    skipped: int = 0
    current_poll_id: str | None = None
    current_message_id: int | None = None
    wrong: list[tuple[int, int]] = field(default_factory=list)   # (savol_idx, tanlangan)
    last_activity: float = field(default_factory=time.monotonic)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    @property
    def total(self) -> int:
        return len(self.questions)


SESSIONS: dict[int, QuizSession] = {}     # user_id -> sessiya
POLL_INDEX: dict[str, int] = {}           # poll_id -> user_id


# ======================================================================
# Yordamchi funksiyalar
# ======================================================================

def _esc(value: Any) -> str:
    return html.escape(str(value), quote=False)


def _cut(text: Any, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _pick(q: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        if k in q and q[k] not in (None, ""):
            return q[k]
    return None


def _normalize(q: Any) -> dict[str, Any] | None:
    """Savolni Telegram cheklovlariga moslaydi; yaroqsiz bo'lsa None qaytaradi."""
    if not isinstance(q, dict):
        return None

    question = _pick(q, "savol", "question", "savol_matni", "matn")
    raw_options = _pick(q, "variantlar", "variants", "options", "javoblar")
    if isinstance(raw_options, dict):
        raw_options = list(raw_options.values())
    if not question or not isinstance(raw_options, (list, tuple)):
        return None

    options = [_cut(o, 100) for o in raw_options if str(o).strip()]
    if not (2 <= len(options) <= 10):
        return None

    correct: int | None = None
    idx = _pick(q, "togri_javob_indeks", "correct_option_id", "correct_index", "togri_indeks")
    if idx is not None:
        try:
            correct = int(idx)
        except (TypeError, ValueError):
            correct = None
    if correct is None:
        # "A"/"B"/... harfi yoki variant matni ko'rinishida kelgan bo'lsa
        ans = _pick(q, "togri_javob", "javob", "correct", "answer")
        if ans is not None:
            ans_s = str(ans).strip()
            if len(ans_s) == 1 and ans_s.upper() in "ABCDEFGHIJ":
                correct = "ABCDEFGHIJ".index(ans_s.upper())
            else:
                for i, o in enumerate(raw_options):
                    if str(o).strip().lower() == ans_s.lower():
                        correct = i
                        break
    if correct is None or not (0 <= correct < len(options)):
        return None

    expl = _pick(q, "izoh", "explanation", "tushuntirish")
    return {
        "savol": str(question).strip(),
        "variantlar": options,
        "togri_javob_indeks": correct,
        "qiyinlik": _pick(q, "qiyinlik", "difficulty") or "",
        "izoh": _cut(expl, 200) if expl else None,
    }


def _grade(percent: float) -> str:
    if percent >= 90:
        return "🏆 A'lo"
    if percent >= 75:
        return "🥇 Yaxshi"
    if percent >= 55:
        return "🥈 Qoniqarli"
    return "📚 Yana mashq qiling"


def _drop_session(session: QuizSession) -> None:
    if SESSIONS.get(session.user_id) is session:
        SESSIONS.pop(session.user_id, None)
    if session.current_poll_id:
        POLL_INDEX.pop(session.current_poll_id, None)
        session.current_poll_id = None


async def _close_poll(bot: Bot, session: QuizSession) -> None:
    if session.current_message_id:
        try:
            await bot.stop_poll(session.chat_id, session.current_message_id)
        except TelegramAPIError:
            pass


# ======================================================================
# Savol yuborish va natija
# ======================================================================

async def _send_next_question(bot: Bot, session: QuizSession) -> bool:
    """True -> savol yuborildi, False -> savollar tugadi. Yaroqsiz savollar o'tkaziladi."""
    while session.index < session.total:
        idx = session.index
        q = session.questions[idx]
        text = _cut(f"[{idx + 1}/{session.total}] {q['savol']}", 300)

        for _attempt in range(3):
            try:
                sent = await bot.send_poll(
                    chat_id=session.chat_id,
                    question=text,
                    options=q["variantlar"],
                    type="quiz",
                    correct_option_id=q["togri_javob_indeks"],
                    explanation=q["izoh"],
                    is_anonymous=False,
                    allows_multiple_answers=False,
                )
            except TelegramRetryAfter as e:
                log.warning("Flood control: %s soniya kutiladi", e.retry_after)
                await asyncio.sleep(e.retry_after + 1)
                continue
            except TelegramBadRequest as e:
                log.error("Savol %s yuborilmadi (o'tkazildi): %s", idx + 1, e)
                break
            else:
                session.current_poll_id = sent.poll.id
                session.current_message_id = sent.message_id
                POLL_INDEX[sent.poll.id] = session.user_id
                session.last_activity = time.monotonic()
                log.info("user=%s savol %s/%s yuborildi poll_id=%s",
                         session.user_id, idx + 1, session.total, sent.poll.id)
                return True

        session.skipped += 1
        session.index += 1
    return False


async def _send_result(bot: Bot, session: QuizSession, *, partial: bool = False) -> None:
    answered = session.index - session.skipped
    base = answered if partial else session.total - session.skipped
    base = max(base, 1)
    percent = session.score / base * 100

    lines = [
        "🛑 <b>Quiz to'xtatildi</b>" if partial else "🏁 <b>Quiz yakunlandi!</b>",
        f"📚 Mavzu: <i>{_esc(_cut(session.topic, 120))}</i>",
        "",
        f"✅ To'g'ri javoblar: <b>{session.score}</b> / {base}",
        f"📊 Natija: <b>{percent:.0f}%</b>  {_grade(percent)}",
    ]
    if session.skipped:
        lines.append(f"⚠️ Texnik sabab bilan o'tkazilgan savollar: {session.skipped}")

    if session.wrong:
        lines += ["", "❌ <b>Xato javob berilgan savollar:</b>"]
        for qi, _chosen in session.wrong[:15]:
            q = session.questions[qi]
            right = q["variantlar"][q["togri_javob_indeks"]]
            lines.append(
                f"{qi + 1}. {_esc(_cut(q['savol'], 70))}\n    ✔️ <i>{_esc(_cut(right, 60))}</i>"
            )
        if len(session.wrong) > 15:
            lines.append(f"… va yana {len(session.wrong) - 15} ta (to'liq javoblar .docx faylda)")

    try:
        await bot.send_message(
            session.chat_id,
            "\n".join(lines)[:4000],
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(),
        )
    except TelegramAPIError as e:
        log.error("Natijani yuborib bo'lmadi: %s", e)


# ======================================================================
# Ommaviy API
# ======================================================================

async def start_quiz_session(
    bot: Bot,
    chat_id: int,
    user_id: int,
    topic: str,
    questions: list[dict[str, Any]],
    docx_path: str | Path | None = None,
) -> None:
    """.docx yuboradi, so'ng interaktiv quizni boshlaydi (private chatda chat_id == user_id)."""
    await abort_session(bot, user_id)

    clean = [n for q in questions if (n := _normalize(q))]
    if len(clean) < len(questions):
        log.warning("%s ta savol yaroqsiz deb tashlandi", len(questions) - len(clean))
    if not clean:
        await bot.send_message(
            chat_id, "❌ Savollar to'g'ri shakllanmadi. Qayta urinib ko'ring.",
            reply_markup=main_menu_keyboard(),
        )
        return

    if docx_path and Path(docx_path).exists():
        try:
            await bot.send_document(
                chat_id,
                FSInputFile(str(docx_path)),
                caption=f"📝 «{_esc(_cut(topic, 80))}» bo'yicha {len(clean)} ta savol, "
                        "javoblar kaliti va izohlar.",
                parse_mode="HTML",
            )
        except TelegramAPIError as e:
            log.error("DOCX yuborilmadi: %s", e)

    session = QuizSession(user_id=user_id, chat_id=chat_id, topic=topic, questions=clean)
    SESSIONS[user_id] = session

    await bot.send_message(
        chat_id,
        f"🧠 Interaktiv quiz boshlandi: <b>{len(clean)}</b> ta savol.\n"
        "Har bir savolga javob bergach keyingisi avtomatik keladi.\n"
        "To'xtatish: /stopquiz",
        parse_mode="HTML",
    )
    async with session.lock:
        if not await _send_next_question(bot, session):
            await _send_result(bot, session)
            _drop_session(session)


async def abort_session(bot: Bot, user_id: int, *, announce: bool = False) -> bool:
    """Faol quiz sessiyasini to'xtatadi. True -> sessiya bor edi."""
    session = SESSIONS.get(user_id)
    if session is None:
        return False
    async with session.lock:
        await _close_poll(bot, session)
        if announce:
            await _send_result(bot, session, partial=True)
        _drop_session(session)
    return True


# ======================================================================
# Handlerlar
# ======================================================================

@router.message(F.text == BTN_QUIZ)
async def ask_quiz_topic(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(QuizCreateStates.waiting_topic)
    await message.answer(
        f"📚 Test tuzish uchun <b>mavzuni</b> yozing ({QUESTION_COUNT} ta savol tuziladi):\n"
        "<i>Masalan: Tijorat banklarida kredit risklarini boshqarish</i>",
        parse_mode="HTML",
        reply_markup=back_keyboard(),
    )


@router.message(StateFilter(QuizCreateStates.waiting_topic), F.text, NOT_MENU)
async def process_quiz_topic(message: Message, state: FSMContext, bot: Bot) -> None:
    topic = (message.text or "").strip()
    if len(topic) < 3:
        await message.answer("Iltimos, test mavzusini to'liqroq yozing (kamida 3 ta belgi).")
        return

    await state.clear()
    wait_msg = await message.answer(
        f"⏳ <b>{QUESTION_COUNT} ta test savoli va .docx fayl tayyorlanmoqda...</b>",
        parse_mode="HTML",
    )
    try:
        quiz_data = await generate_quiz(mavzu=topic, daraja="bakalavr", count=QUESTION_COUNT)
        if isinstance(quiz_data, dict):
            questions = quiz_data.get("testlar") or quiz_data.get("questions") or []
        else:
            questions = list(quiz_data or [])
        if not questions:
            raise ValueError("Gemini savollarni qaytarmadi")

        out_dir = Path(tempfile.gettempdir()) / "ai_slide_bot_quizzes"
        out_dir.mkdir(parents=True, exist_ok=True)
        safe = "".join(c for c in topic if c.isalnum() or c in " _-").strip()[:35] or "Mavzu"
        docx_path = out_dir / f"Test_{safe}_{int(time.time())}.docx"
        built = await asyncio.to_thread(
            build_quiz_docx, quiz_data=quiz_data, output_path=docx_path
        )
        if built and Path(str(built)).exists():
            docx_path = Path(str(built))
    except Exception as exc:  # noqa: BLE001
        log.exception("Quiz generatsiya xatosi")
        try:
            await wait_msg.delete()
        except TelegramAPIError:
            pass
        await message.answer(
            f"❌ Test yaratishda xatolik yuz berdi:\n<code>{_esc(exc)}</code>",
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(),
        )
        return

    try:
        await wait_msg.delete()
    except TelegramAPIError:
        pass

    await start_quiz_session(
        bot=bot,
        chat_id=message.chat.id,
        user_id=message.from_user.id,
        topic=topic,
        questions=questions,
        docx_path=docx_path,
    )


@router.poll_answer()
async def handle_quiz_poll_answer(poll_answer: PollAnswer, bot: Bot) -> None:
    log.info("poll_answer keldi: poll_id=%s user=%s options=%s",
             poll_answer.poll_id,
             poll_answer.user.id if poll_answer.user else None,
             poll_answer.option_ids)

    user_id = POLL_INDEX.get(poll_answer.poll_id)
    if user_id is None:
        return
    session = SESSIONS.get(user_id)
    if session is None:
        POLL_INDEX.pop(poll_answer.poll_id, None)
        return

    async with session.lock:
        if session.current_poll_id != poll_answer.poll_id or not poll_answer.option_ids:
            return
        POLL_INDEX.pop(poll_answer.poll_id, None)
        session.current_poll_id = None
        session.last_activity = time.monotonic()

        idx = session.index
        chosen = poll_answer.option_ids[0]
        if chosen == session.questions[idx]["togri_javob_indeks"]:
            session.score += 1
        else:
            session.wrong.append((idx, chosen))
        session.index += 1

        if await _send_next_question(bot, session):
            return
        await _send_result(bot, session)
        _drop_session(session)


@router.message(Command("stopquiz"))
async def stop_quiz(message: Message, bot: Bot) -> None:
    if not await abort_session(bot, message.from_user.id, announce=True):
        await message.answer("Faol quiz yo'q.", reply_markup=main_menu_keyboard())


@router.message(Command("quizdebug"))
async def quiz_debug(message: Message, bot: Bot) -> None:
    s = SESSIONS.get(message.from_user.id)
    wh = await bot.get_webhook_info()
    await message.answer(
        f"session: {'bor' if s else 'yo‘q'}\n"
        f"index/ball: {(s.index, s.score) if s else '-'}\n"
        f"current_poll_id: {s.current_poll_id if s else '-'}\n"
        f"webhook url: {wh.url or '(yo‘q)'}\n"
        f"pending: {wh.pending_update_count}\n"
        f"allowed_updates: {wh.allowed_updates}",
        parse_mode=None,
    )


async def quiz_janitor(bot: Bot) -> None:
    """Javob bermay ketgan sessiyalarni tozalaydi (xotira oqishini oldini oladi)."""
    while True:
        await asyncio.sleep(60)
        now = time.monotonic()
        for s in [x for x in list(SESSIONS.values()) if now - x.last_activity > SESSION_TTL]:
            try:
                async with s.lock:
                    await _close_poll(bot, s)
                    await _send_result(bot, s, partial=True)
                    _drop_session(s)
            except Exception:  # noqa: BLE001
                log.exception("janitor xatosi")


from __future__ import annotations

import asyncio
import io
import tempfile
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

pro_slide_router = Router(name="pro_slide")

PRO_THEMES = {
    "corp_navy": {
        "label": "🏛 Corporate Navy",
        "bg": (12, 22, 42),
        "panel": (20, 34, 62),
        "accent": (56, 189, 248),
        "accent2": (245, 197, 66),
        "text": (248, 250, 252),
        "muted": (195, 212, 236),
    },
    "acad_ivory": {
        "label": "🎓 Academic Ivory",
        "bg": (248, 246, 240),
        "panel": (255, 255, 255),
        "accent": (30, 64, 175),
        "accent2": (180, 83, 9),
        "text": (17, 24, 39),
        "muted": (55, 65, 81),
    },
    "exec_slate": {
        "label": "💼 Executive Slate",
        "bg": (18, 20, 26),
        "panel": (30, 34, 44),
        "accent": (167, 139, 250),
        "accent2": (52, 211, 153),
        "text": (249, 250, 251),
        "muted": (203, 213, 225),
    },
    "mod_emerald": {
        "label": "🌿 Modern Emerald",
        "bg": (10, 28, 24),
        "panel": (18, 46, 40),
        "accent": (16, 185, 129),
        "accent2": (250, 204, 21),
        "text": (243, 253, 249),
        "muted": (186, 224, 210),
    },
}


class ProSlideStates(StatesGroup):
    waiting_topic = State()
    waiting_count = State()
    waiting_theme = State()


def _count_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="6 ta slayd", callback_data="proslide:cnt:6"),
                InlineKeyboardButton(text="8 ta slayd", callback_data="proslide:cnt:8"),
            ],
            [
                InlineKeyboardButton(text="10 ta slayd", callback_data="proslide:cnt:10"),
                InlineKeyboardButton(text="12 ta slayd", callback_data="proslide:cnt:12"),
            ],
        ]
    )


def _theme_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🏛 Corporate Navy", callback_data="proslide:theme:corp_navy"),
                InlineKeyboardButton(text="🎓 Academic Ivory", callback_data="proslide:theme:acad_ivory"),
            ],
            [
                InlineKeyboardButton(text="💼 Executive Slate", callback_data="proslide:theme:exec_slate"),
                InlineKeyboardButton(text="🌿 Modern Emerald", callback_data="proslide:theme:mod_emerald"),
            ],
        ]
    )


def _frame_photo(photo_bytes: bytes, theme: dict) -> io.BytesIO | None:
    try:
        im = Image.open(io.BytesIO(photo_bytes)).convert("RGBA")
        im = im.resize((760, 480), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (784, 504), (*theme["panel"], 255))
        draw = ImageDraw.Draw(canvas, "RGBA")
        draw.rounded_rectangle([0, 0, 783, 503], radius=22, outline=(*theme["accent"], 220), width=4)
        mask = Image.new("L", (760, 480), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, 760, 480], radius=18, fill=255)
        canvas.paste(im, (12, 12), mask)
        out = io.BytesIO()
        canvas.convert("RGB").save(out, format="PNG")
        out.seek(0)
        return out
    except Exception:
        return None


def _normalize_slides(raw_slides: list[dict], topic: str, count: int) -> list[dict]:
    items = []
    for i, sl in enumerate(raw_slides or [], 1):
        title = str(sl.get("title") or sl.get("sarlavha") or f"{i}-bo'lim").strip()
        bullets = sl.get("bullets") or sl.get("bandlar") or sl.get("points") or []
        if isinstance(bullets, str):
            bullets = [b.strip(" -•") for b in bullets.splitlines() if b.strip()]
        bullets = [str(b).strip() for b in bullets if str(b).strip()][:5]
        if not bullets:
            txt = str(sl.get("content") or sl.get("matn") or "").strip()
            bullets = [s.strip() for s in txt.split(".") if s.strip()][:4] or [
                f"«{topic}» bo'yicha asosiy tahliliy ko'rsatkichlar va yondashuvlar."
            ]
        items.append({"title": title, "bullets": bullets})
    while len(items) < count:
        idx = len(items) + 1
        items.append(
            {
                "title": f"{idx}-yo'nalish: Amaliy tahlil va istiqbollar",
                "bullets": [
                    f"«{topic}» doirasida zamonaviy mexanizmlarni joriy etish.",
                    "Samaradorlik mezonlari va kutilayotgan iqtisodiy-ijtimoiy natijalar.",
                    "Kelgusi bosqichlar uchun strategik tavsiyalar.",
                ],
            }
        )
    return items[:count]


def build_professional_pptx(
    topic: str,
    slides: list[dict],
    theme_key: str,
    photos_bytes: list[bytes],
    output_path: str,
) -> str:
    theme = PRO_THEMES.get(theme_key, PRO_THEMES["corp_navy"])
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    def set_bg(sl):
        f = sl.background.fill
        f.solid()
        f.fore_color.rgb = RGBColor(*theme["bg"])

    # 1. Sarlavha slaydi
    s0 = prs.slides.add_slide(blank)
    set_bg(s0)
    bar = s0.shapes.add_shape(1, Inches(0.8), Inches(1.45), Inches(0.14), Inches(4.4))
    bar.fill.solid()
    bar.fill.fore_color.rgb = RGBColor(*theme["accent"])
    bar.line.fill.background()

    tb_tag = s0.shapes.add_textbox(Inches(1.2), Inches(1.45), Inches(7.5), Inches(0.5))
    p_tag = tb_tag.text_frame.paragraphs[0]
    p_tag.text = "PROFESSIONAL TAQDIMOT"
    p_tag.font.size = Pt(15)
    p_tag.font.bold = True
    p_tag.font.color.rgb = RGBColor(*theme["accent2"])

    tb_main = s0.shapes.add_textbox(Inches(1.2), Inches(2.05), Inches(10.8), Inches(2.3))
    tf_m = tb_main.text_frame
    tf_m.word_wrap = True
    p_m = tf_m.paragraphs[0]
    p_m.text = topic
    p_m.font.size = Pt(38)
    p_m.font.bold = True
    p_m.font.color.rgb = RGBColor(*theme["text"])

    tb_sub = s0.shapes.add_textbox(Inches(1.2), Inches(4.65), Inches(10.5), Inches(1.0))
    tf_s = tb_sub.text_frame
    tf_s.word_wrap = True
    p_s = tf_s.paragraphs[0]
    p_s.text = f"Tuzilma: Mundarija + {len(slides)} ta tahliliy slayd va yakuniy xulosalar"
    p_s.font.size = Pt(18)
    p_s.font.color.rgb = RGBColor(*theme["muted"])

    # 2. Reja / Mundarija slaydi
    s_toc = prs.slides.add_slide(blank)
    set_bg(s_toc)
    tb_toc_h = s_toc.shapes.add_textbox(Inches(0.8), Inches(0.55), Inches(11.5), Inches(0.85))
    p_th = tb_toc_h.text_frame.paragraphs[0]
    p_th.text = "Taqdimot rejasi (Mundarija)"
    p_th.font.size = Pt(28)
    p_th.font.bold = True
    p_th.font.color.rgb = RGBColor(*theme["text"])

    tb_toc = s_toc.shapes.add_textbox(Inches(0.95), Inches(1.65), Inches(11.3), Inches(5.2))
    tf_toc = tb_toc.text_frame
    tf_toc.word_wrap = True
    for i, sl in enumerate(slides, 1):
        p = tf_toc.paragraphs[0] if i == 1 else tf_toc.add_paragraph()
        p.text = f"{i:02d}.  {sl['title']}"
        p.font.size = Pt(18)
        p.font.color.rgb = RGBColor(*theme["muted"])
        p.space_after = Pt(10)

    # 3. Asosiy kontent slaydlari (chapda tahliliy matn, o'ngda Pixabay foto yoki KPI panel)
    for idx, sl in enumerate(slides, 1):
        slide = prs.slides.add_slide(blank)
        set_bg(slide)

        top_line = slide.shapes.add_shape(1, Inches(0.75), Inches(0.42), Inches(11.83), Inches(0.05))
        top_line.fill.solid()
        top_line.fill.fore_color.rgb = RGBColor(*theme["accent"])
        top_line.line.fill.background()

        tb_h = slide.shapes.add_textbox(Inches(0.75), Inches(0.58), Inches(11.8), Inches(0.95))
        tf_h = tb_h.text_frame
        tf_h.word_wrap = True
        p_h = tf_h.paragraphs[0]
        p_h.text = f"{idx:02d} | {sl['title']}"
        p_h.font.size = Pt(25)
        p_h.font.bold = True
        p_h.font.color.rgb = RGBColor(*theme["text"])

        photo_io = None
        if photos_bytes and (idx - 1) < len(photos_bytes) and photos_bytes[idx - 1]:
            photo_io = _frame_photo(photos_bytes[idx - 1], theme)

        body_width = Inches(6.1) if photo_io else Inches(11.6)
        tb_b = slide.shapes.add_textbox(Inches(0.75), Inches(1.75), body_width, Inches(5.1))
        tf_b = tb_b.text_frame
        tf_b.word_wrap = True
        for bi, b_txt in enumerate(sl["bullets"]):
            p = tf_b.paragraphs[0] if bi == 0 else tf_b.add_paragraph()
            p.text = f"▸  {b_txt}"
            p.font.size = Pt(17)
            p.font.color.rgb = RGBColor(*theme["muted"])
            p.space_after = Pt(14)

        if photo_io:
            slide.shapes.add_picture(photo_io, Inches(7.1), Inches(1.85), width=Inches(5.45))

    # 4. Yakuniy xulosa slaydi
    s_end = prs.slides.add_slide(blank)
    set_bg(s_end)
    tb_e = s_end.shapes.add_textbox(Inches(1.0), Inches(2.4), Inches(11.3), Inches(1.3))
    p_e = tb_e.text_frame.paragraphs[0]
    p_e.text = "E'tiboringiz uchun rahmat!"
    p_e.font.size = Pt(40)
    p_e.font.bold = True
    p_e.font.color.rgb = RGBColor(*theme["accent"])

    tb_e2 = s_end.shapes.add_textbox(Inches(1.0), Inches(3.85), Inches(11.3), Inches(1.0))
    p_e2 = tb_e2.text_frame.paragraphs[0]
    p_e2.text = f"Mavzu: {topic} • Savol-javoblar uchun tayyormiz"
    p_e2.font.size = Pt(19)
    p_e2.font.color.rgb = RGBColor(*theme["muted"])

    prs.save(output_path)
    return output_path


@pro_slide_router.message(F.text == "🖼️ Professional slayd")
async def start_pro_slide(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(ProSlideStates.waiting_topic)
    await message.answer(
        "🖼️ <b>Professional slayd yaratish</b>\n\n"
        "Taqdimot mavzusini yozing (masalan: <i>O'zbekistonda moliya texnologiyalarining rivojlanishi</i>):",
        parse_mode="HTML",
    )


@pro_slide_router.message(StateFilter(ProSlideStates.waiting_topic), F.text)
async def pro_slide_topic(message: Message, state: FSMContext):
    topic = (message.text or "").strip()
    if topic.startswith("/") or topic == "🖼️ Professional slayd":
        return
    await state.update_data(topic=topic)
    await state.set_state(ProSlideStates.waiting_count)
    await message.answer(
        "📊 <b>Asosiy slaydlar sonini tanlang</b> <i>(Sarlavha, Mundarija va Yakuniy slayd qo'shimcha ravishda qo'shiladi)</i>:",
        reply_markup=_count_kb(),
        parse_mode="HTML",
    )


@pro_slide_router.callback_query(F.data.startswith("proslide:cnt:"))
async def pro_slide_count(call: CallbackQuery, state: FSMContext):
    await call.answer()
    cnt = int(call.data.split(":")[-1])
    await state.update_data(count=cnt)
    await state.set_state(ProSlideStates.waiting_theme)
    await call.message.edit_text(
        "🎨 <b>Executive dizayn shablonini tanlang:</b>",
        reply_markup=_theme_kb(),
        parse_mode="HTML",
    )


@pro_slide_router.callback_query(F.data.startswith("proslide:theme:"))
async def pro_slide_generate(call: CallbackQuery, state: FSMContext):
    await call.answer()
    theme_key = call.data.split(":")[-1]
    data = await state.get_data()
    topic = data.get("topic") or "Professional taqdimot"
    count = int(data.get("count") or 8)
    await state.clear()

    status = await call.message.edit_text(
        f"🖼️ <b>Professional taqdimot tayyorlanmoqda...</b>\n"
        f"• Mavzu: <i>{topic}</i>\n"
        f"• AI tahliliy matn + Pixabay rasmlar yuklanmoqda...",
        parse_mode="HTML",
    )

    try:
        from ai.text_generator import _fallback_slides, generate_slides
        from presentation.stock_media import fetch_pixabay_images_batch

        try:
            raw_slides = await generate_slides(
                mavzu=topic,
                slayd_soni=count,
                tahlil_json={"mavzu": topic, "maqsad": "Professional taqdimot"},
                konsepsiya_json={"uslub": theme_key},
            )
        except Exception:
            raw_slides = _fallback_slides(topic, count)

        slides = _normalize_slides(raw_slides, topic, count)
        photos = await fetch_pixabay_images_batch(topic, count=count)

        tmp_dir = Path(tempfile.mkdtemp(prefix="pro_slide_"))
        out_file = tmp_dir / "professional_taqdimot.pptx"
        await asyncio.to_thread(
            build_professional_pptx,
            topic,
            slides,
            theme_key,
            photos,
            str(out_file),
        )

        await status.delete()
        await call.message.answer_document(
            FSInputFile(str(out_file)),
            caption=(
                f"🖼️ <b>Professional taqdimot tayyor!</b>\n"
                f"📌 Mavzu: <b>{topic}</b>\n"
                f"📑 Jami: <b>{count + 3} ta slayd</b> (Sarlavha + Mundarija + {count} ta asosiy + Yakun)"
            ),
            parse_mode="HTML",
        )
    except Exception as exc:
        await status.edit_text(f"❌ Professional slayd yaratishda xatolik: {exc}")

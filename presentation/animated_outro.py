from __future__ import annotations

import asyncio
import io
import math
import re
import tempfile
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

animated_outro_router = Router(name="animated_outro")

OUTRO_STYLES = {
    "neon_pulse": {
        "label": "🌌 Cyber Neon",
        "bg": (10, 15, 30),
        "card": (18, 28, 52),
        "c1": (0, 229, 255),
        "c2": (124, 77, 255),
        "text": (245, 248, 255),
        "muted": (178, 198, 228),
    },
    "royal_gold": {
        "label": "👑 Royal Gold",
        "bg": (18, 16, 24),
        "card": (32, 28, 42),
        "c1": (245, 197, 66),
        "c2": (217, 119, 6),
        "text": (252, 248, 238),
        "muted": (212, 200, 176),
    },
    "emerald_wave": {
        "label": "🌿 Emerald Tech",
        "bg": (8, 24, 22),
        "card": (15, 42, 38),
        "c1": (16, 185, 129),
        "c2": (163, 230, 53),
        "text": (242, 253, 248),
        "muted": (176, 216, 202),
    },
    "sunset_glow": {
        "label": "🔥 Sunset Coral",
        "bg": (26, 14, 22),
        "card": (44, 22, 36),
        "c1": (251, 113, 133),
        "c2": (251, 146, 60),
        "text": (255, 246, 244),
        "muted": (225, 190, 195),
    },
}


class AnimOutroStates(StatesGroup):
    waiting_topic = State()
    waiting_points = State()
    waiting_style = State()


def _style_kb() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text="🌌 Cyber Neon", callback_data="animoutro:style:neon_pulse"),
            InlineKeyboardButton(text="👑 Royal Gold", callback_data="animoutro:style:royal_gold"),
        ],
        [
            InlineKeyboardButton(text="🌿 Emerald Tech", callback_data="animoutro:style:emerald_wave"),
            InlineKeyboardButton(text="🔥 Sunset Coral", callback_data="animoutro:style:sunset_glow"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _load_fonts():
    for path in (
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return (
                ImageFont.truetype(path, 28),
                ImageFont.truetype(path, 18),
                ImageFont.truetype(path, 15),
                ImageFont.truetype(path, 22),
            )
        except Exception:
            pass
    d = ImageFont.load_default()
    return d, d, d, d


def _parse_bullets(raw: str, topic: str) -> list[str]:
    text = (raw or "").strip()
    if text.lower() in ("-", ".", "avto", "auto", "yoq", "yo'q"):
        return [
            f"«{topic}» bo'yicha asosiy nazariy va amaliy natijalar umumlashtirildi.",
            "Samaradorlikni oshirish uchun bosqichma-bosqich yechimlar taklif etildi.",
            "Kelgusi rivojlanish va amaliy tatbiq yo'nalishlari belgilandi.",
        ]
    lines = [re.sub(r"^[-\u2022*\d.)\s]+", "", ln).strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) == 1 and ";" in lines[0]:
        lines = [x.strip() for x in lines[0].split(";") if x.strip()]
    if not lines:
        lines = [f"«{topic}» mavzusi bo'yicha yakuniy xulosalar."]
    return lines[:4]


def _render_frame(
    topic: str,
    bullets: list[str],
    style_key: str,
    frame_idx: int,
    total_frames: int,
) -> Image.Image:
    cfg = OUTRO_STYLES.get(style_key, OUTRO_STYLES["neon_pulse"])
    w, h = 960, 540
    img = Image.new("RGBA", (w, h), (*cfg["bg"], 255))
    draw = ImageDraw.Draw(img, "RGBA")
    f_title, f_body, f_small, f_thanks = _load_fonts()

    t = frame_idx / max(1, total_frames - 1)
    angle = t * 2 * math.pi

    for gx in range(32, w, 48):
        draw.line([(gx, 24), (gx, h - 24)], fill=(*cfg["c1"], 16), width=1)
    for gy in range(24, h, 48):
        draw.line([(32, gy), (w - 32, gy)], fill=(*cfg["c2"], 16), width=1)

    draw.rounded_rectangle(
        [24, 24, w - 24, h - 24],
        radius=24,
        fill=(*cfg["card"], 225),
        outline=(*cfg["c1"], 165),
        width=2,
    )

    draw.rounded_rectangle([48, 44, 232, 78], radius=12, fill=(*cfg["c2"], 235))
    draw.text((64, 52), "YAKUNIY XULOSA", fill=(12, 18, 34, 255), font=f_small)

    title_txt = (topic or "Taqdimot yakuni")[:38]
    draw.text((48, 92), title_txt, fill=(*cfg["text"], 255), font=f_title)

    bar_w = int(520 * min(1.0, t * 1.15))
    draw.rounded_rectangle([48, 134, 568, 140], radius=3, fill=(255, 255, 255, 35))
    if bar_w > 6:
        draw.rounded_rectangle([48, 134, 48 + bar_w, 140], radius=3, fill=(*cfg["c1"], 245))

    for bi, b_txt in enumerate(bullets):
        appear_at = 0.10 + bi * 0.16
        if t < appear_at:
            continue
        local_p = min(1.0, (t - appear_at) / 0.18)
        slide_x = int((1.0 - local_p) * 28)
        alpha = int(60 + 195 * local_p)
        by = 162 + bi * 68

        draw.rounded_rectangle(
            [48 + slide_x, by, 575 + slide_x, by + 54],
            radius=14,
            fill=(10, 16, 32, int(195 * local_p)),
            outline=(*cfg["c1"], int(140 * local_p)),
            width=1,
        )
        draw.ellipse(
            [62 + slide_x, by + 16, 84 + slide_x, by + 38],
            fill=(*cfg["c2"], alpha),
        )
        draw.text((69 + slide_x, by + 18), str(bi + 1), fill=(12, 18, 34, 255), font=f_small)
        draw.text((96 + slide_x, by + 17), b_txt[:46], fill=(*cfg["muted"], alpha), font=f_body)

    cx, cy = 765, 255
    pulse = 1.0 + 0.08 * math.sin(angle * 2)
    for r_base, col, w_line in [
        (126 * pulse, (*cfg["c2"], 110), 4),
        (94, (*cfg["c1"], 175), 5),
        (62 / pulse, (*cfg["c2"], 220), 4),
    ]:
        draw.ellipse(
            [cx - r_base, cy - r_base * 0.72, cx + r_base, cy + r_base * 0.72],
            outline=col,
            width=w_line,
        )

    sz = int(46 * pulse)
    dx = int(sz * 0.86)
    dy = int(sz * 0.5)
    c1, c2 = cfg["c1"], cfg["c2"]
    c_dark = (max(0, c1[0] - 60), max(0, c1[1] - 60), max(0, c1[2] - 60))
    draw.polygon([(cx, cy - sz), (cx + dx, cy - dy), (cx, cy), (cx - dx, cy - dy)], fill=(*c1, 240))
    draw.polygon([(cx - dx, cy - dy), (cx, cy), (cx, cy + sz), (cx - dx, cy + dy)], fill=(*c_dark, 240))
    draw.polygon([(cx, cy), (cx + dx, cy - dy), (cx + dx, cy + dy), (cx, cy + sz)], fill=(*c2, 240))

    for k in range(3):
        a_k = angle + k * (2 * math.pi / 3)
        ox = cx + math.cos(a_k) * 112
        oy = cy + math.sin(a_k) * 78
        draw.ellipse([ox - 7, oy - 7, ox + 7, oy + 7], fill=(*cfg["c1"], 250))

    thanks_p = max(0.0, min(1.0, (t - 0.35) / 0.35))
    draw.rounded_rectangle(
        [48, 446, w - 48, 496],
        radius=16,
        fill=(*cfg["c1"], int(40 + 185 * thanks_p)),
        outline=(*cfg["c1"], 220),
        width=2,
    )
    thanks_color = (10, 16, 30, 255) if thanks_p > 0.55 else (*cfg["text"], 255)
    draw.text((295, 458), "E'tiboringiz uchun rahmat!", fill=thanks_color, font=f_thanks)

    return img.convert("P", palette=Image.Palette.ADAPTIVE, colors=128)


def build_animated_outro_assets(
    topic: str,
    bullets: list[str],
    style_key: str,
    gif_path: str,
    pptx_path: str,
) -> tuple[str, str]:
    total_frames = 24
    frames = [_render_frame(topic, bullets, style_key, i, total_frames) for i in range(total_frames)]
    durations = [110] * (total_frames - 1) + [1400]
    frames[0].save(
        gif_path,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )

    cfg = OUTRO_STYLES.get(style_key, OUTRO_STYLES["neon_pulse"])
    final_rgb = frames[-1].convert("RGB")
    img_buf = io.BytesIO()
    final_rgb.save(img_buf, format="PNG")
    img_buf.seek(0)

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = RGBColor(*cfg["bg"])

    tb = slide.shapes.add_textbox(Inches(0.65), Inches(0.45), Inches(6.0), Inches(1.1))
    tf = tb.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.text = f"Yakuniy xulosa: {topic}"
    p0.font.size = Pt(25)
    p0.font.bold = True
    p0.font.color.rgb = RGBColor(*cfg["text"])

    tb2 = slide.shapes.add_textbox(Inches(0.65), Inches(1.7), Inches(5.7), Inches(4.5))
    tf2 = tb2.text_frame
    tf2.word_wrap = True
    for i, b in enumerate(bullets):
        p = tf2.paragraphs[0] if i == 0 else tf2.add_paragraph()
        p.text = f"✓  {b}"
        p.font.size = Pt(17)
        p.font.color.rgb = RGBColor(*cfg["muted"])
        p.space_after = Pt(14)

    tb3 = slide.shapes.add_textbox(Inches(0.65), Inches(6.25), Inches(5.7), Inches(0.7))
    p3 = tb3.text_frame.paragraphs[0]
    p3.text = "E'tiboringiz uchun rahmat!"
    p3.font.size = Pt(22)
    p3.font.bold = True
    p3.font.color.rgb = RGBColor(*cfg["c1"])

    slide.shapes.add_picture(img_buf, Inches(6.55), Inches(1.35), width=Inches(6.25))
    prs.save(pptx_path)
    return gif_path, pptx_path


@animated_outro_router.message(F.text == "🎬 Animatsiyali yakun")
async def start_anim_outro(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(AnimOutroStates.waiting_topic)
    await message.answer(
        "🎬 <b>Animatsiyali yakun</b>\n\n"
        "Taqdimot mavzusini yozing (masalan: <i>Raqamli iqtisodiyot istiqbollari</i>):",
        parse_mode="HTML",
    )


@animated_outro_router.message(StateFilter(AnimOutroStates.waiting_topic), F.text)
async def anim_outro_topic(message: Message, state: FSMContext):
    topic = (message.text or "").strip()
    if topic.startswith("/") or topic == "🎬 Animatsiyali yakun":
        return
    await state.update_data(topic=topic)
    await state.set_state(AnimOutroStates.waiting_points)
    await message.answer(
        "Endi yakuniy slaydda chiqadigan <b>2–4 ta asosiy xulosa bandini</b> har birini yangi qatordan yozing.\n"
        "<i>(Agar botning o'zi mavzuga mos xulosa tuzishini xohlasangiz, shunchaki <b>avto</b> deb yozing)</i>:",
        parse_mode="HTML",
    )


@animated_outro_router.message(StateFilter(AnimOutroStates.waiting_points), F.text)
async def anim_outro_points(message: Message, state: FSMContext):
    data = await state.get_data()
    topic = data.get("topic", "Taqdimot")
    bullets = _parse_bullets(message.text or "", topic)
    await state.update_data(bullets=bullets)
    await state.set_state(AnimOutroStates.waiting_style)
    await message.answer(
        "🎨 <b>Animatsiya uslubini tanlang:</b>",
        reply_markup=_style_kb(),
        parse_mode="HTML",
    )


@animated_outro_router.callback_query(F.data.startswith("animoutro:style:"))
async def anim_outro_generate(call: CallbackQuery, state: FSMContext):
    await call.answer()
    style_key = call.data.split(":")[-1]
    data = await state.get_data()
    topic = data.get("topic") or "Taqdimot yakuni"
    bullets = data.get("bullets") or _parse_bullets("avto", topic)
    await state.clear()

    status = await call.message.answer("🎬 Animatsiyali yakun va PPTX slayd tayyorlanmoqda...")
    tmp_dir = Path(tempfile.mkdtemp(prefix="anim_outro_"))
    gif_file = tmp_dir / "animatsiyali_yakun.gif"
    pptx_file = tmp_dir / "yakuniy_slayd.pptx"

    try:
        await asyncio.to_thread(
            build_animated_outro_assets,
            topic,
            bullets,
            style_key,
            str(gif_file),
            str(pptx_file),
        )
        await status.delete()
        await call.message.answer_animation(
            FSInputFile(str(gif_file)),
            caption=f"🎬 <b>Animatsiyali yakun:</b> {topic}\n✨ Telegramda jonli o'ynaydi va taqdimot yakunida ko'rsatishga tayyor.",
            parse_mode="HTML",
        )
        await call.message.answer_document(
            FSInputFile(str(pptx_file)),
            caption="📎 PowerPoint taqdimotingiz oxiriga qo'shish uchun tayyor <b>.pptx</b> yakuniy slayd.",
            parse_mode="HTML",
        )
    except Exception as exc:
        await status.edit_text(f"❌ Animatsiyali yakun yaratishda xatolik: {exc}")

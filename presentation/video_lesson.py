from presentation._remote_video import _try_remote_render
import gc, os, httpx
_VIDEO_LOCK = asyncio.Semaphore(1)
from __future__ import annotations

import asyncio
import io
import subprocess
import tempfile
from pathlib import Path

import edge_tts
import imageio_ffmpeg
from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message
from docx import Document
from docx.shared import Pt
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt as PptxPt

video_lesson_router = Router(name="video_lesson")


class VideoLessonStates(StatesGroup):
    waiting_topic = State()
    waiting_duration = State()


def _duration_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⏱ 60 soniya (Reels / Shorts)", callback_data="vidlesson:dur:60"),
                InlineKeyboardButton(text="⏱ 75 soniya (Standart)", callback_data="vidlesson:dur:75"),
            ],
            [
                InlineKeyboardButton(text="⏱ 90 soniya (Kengaytirilgan dars)", callback_data="vidlesson:dur:90"),
            ],
        ]
    )


def _fallback_script(topic: str, duration: int) -> dict:
    step = max(10, duration // 6)
    rows = [
        {
            "vaqt": f"0-{step} s",
            "bosqich": "Hook (Qiziqtirish)",
            "kadr": "Dinamik sarlavha va mavzuga oid asosiy savol",
            "ekran_matni": f"{topic[:34]}",
            "voice_over": f"Assalomu alaykum! Bugun siz bilan {topic} mavzusining eng muhim jihatlarini sodda va aniq tahlil qilamiz.",
        },
        {
            "vaqt": f"{step}-{step*2} s",
            "bosqich": "Muammo va dolzarblik",
            "kadr": "Muammoli holat infografikasi",
            "ekran_matni": "Nima uchun bu muhim?",
            "voice_over": f"Ko'pchilik {topic} jarayonida asosiy qoidalar va tizimli yondashuvga yetarlicha e'tibor bermaydi.",
        },
        {
            "vaqt": f"{step*2}-{step*3} s",
            "bosqich": "Asosiy faktlar",
            "kadr": "Asosiy tushunchalar kartochkasi",
            "ekran_matni": "Asosiy tamoyillar",
            "voice_over": "Birinchidan, nazariy asoslarni to'g'ri tushunish; ikkinchidan, amaliy vositalarni o'z o'rnida qo'llash zarur.",
        },
        {
            "vaqt": f"{step*3}-{step*4} s",
            "bosqich": "Amaliy yechim",
            "kadr": "Bosqichma-bosqich harakatlar sxemasi",
            "ekran_matni": "Amaliy qadamlar rejasi",
            "voice_over": "Jarayonni kichik bosqichlarga bo'lib, har bir natijani muntazam nazorat qilib borish eng samarali yo'ldir.",
        },
        {
            "vaqt": f"{step*4}-{step*5} s",
            "bosqich": "Kutilayotgan natija",
            "kadr": "O'sish ko'rsatkichlari va natija",
            "ekran_matni": "Samaradorlik va natija",
            "voice_over": "Ushbu yondashuv orqali vaqtni tejash, xatolarni kamaytirish va yuqori natijaga erishish mumkin.",
        },
        {
            "vaqt": f"{step*5}-{duration} s",
            "bosqich": "Yakun va xulosa",
            "kadr": "Yakuniy xulosa kartasi",
            "ekran_matni": "E'tiboringiz uchun rahmat!",
            "voice_over": f"Bugungi video darsimizda {topic} bo'yicha eng muhim bilimlarni ko'rib chiqdik. E'tiboringiz uchun rahmat!",
        },
    ]
    return {"davomiylik_soniya": duration, "qatorlar": rows}


def _load_fonts():
    for path in (
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return (
                ImageFont.truetype(path, 38),
                ImageFont.truetype(path, 22),
                ImageFont.truetype(path, 18),
            )
        except Exception:
            pass
    d = ImageFont.load_default()
    return d, d, d


def _wrap_text(text: str, max_chars: int = 44) -> list[str]:
    words = (text or "").split()
    lines, cur = [], []
    for w in words:
        if sum(len(x) + 1 for x in cur) + len(w) <= max_chars:
            cur.append(w)
        else:
            if cur:
                lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines[:7]


def _render_scene_png(row: dict, idx: int, total: int, photo_bytes: bytes | None, out_png: Path) -> None:
    w, h = 1280, 720
    img = Image.new("RGBA", (w, h), (12, 19, 36, 255))
    draw = ImageDraw.Draw(img, "RGBA")
    f_title, f_body, f_small = _load_fonts()

    # Fon to'ri va ramka
    for gx in range(40, w, 64):
        draw.line([(gx, 32), (gx, h - 32)], fill=(56, 189, 248, 16), width=1)
    draw.rounded_rectangle([32, 32, w - 32, h - 32], radius=26, fill=(18, 29, 54, 235), outline=(56, 189, 248, 175), width=2)

    # Yuqori badge
    draw.rounded_rectangle([64, 58, 430, 102], radius=14, fill=(56, 189, 248, 240))
    badge_txt = f"{idx}/{total}  |  {str(row.get('bosqich', 'DARS')).upper()}"
    draw.text((82, 68), badge_txt[:34], fill=(10, 16, 30, 255), font=f_small)

    # Sarlavha
    title = str(row.get("ekran_matni") or "Video dars")[:36]
    draw.text((64, 126), title, fill=(248, 250, 252, 255), font=f_title)

    # Diktor matni (subtitr sifatida ekranda)
    lines = _wrap_text(str(row.get("voice_over") or ""), max_chars=42)
    for li, ln in enumerate(lines):
        draw.text((64, 210 + li * 36), ln, fill=(203, 213, 225, 255), font=f_body)

    # Pastki progress bar
    prog = int((w - 128) * (idx / max(1, total)))
    draw.rounded_rectangle([64, h - 66, w - 64, h - 54], radius=6, fill=(255, 255, 255, 35))
    draw.rounded_rectangle([64, h - 66, 64 + prog, h - 54], radius=6, fill=(245, 197, 66, 245))

    # O'ng taraf: Pixabay rasm yoki vizual kadr
    if photo_bytes:
        try:
            ph = Image.open(io.BytesIO(photo_bytes)).convert("RGBA").resize((520, 440), Image.Resampling.LANCZOS)
            mask = Image.new("L", (520, 440), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, 520, 440], radius=22, fill=255)
            img.paste(ph, (696, 130), mask)
            draw.rounded_rectangle([696, 130, 1216, 570], radius=22, outline=(56, 189, 248, 210), width=3)
        except Exception:
            pass
    else:
        draw.rounded_rectangle([696, 130, 1216, 570], radius=22, fill=(25, 40, 72, 240), outline=(245, 197, 66, 180), width=2)
        k_lines = _wrap_text(str(row.get("kadr") or ""), max_chars=30)
        for ki, kl in enumerate(k_lines):
            draw.text((726, 240 + ki * 34), kl, fill=(245, 197, 66, 255), font=f_body)

    img.convert("RGB").save(out_png, format="PNG")


async def _synth_uzbek_tts(text: str, mp3_path: Path) -> bool:
    for voice in ("uz-UZ-MadinaNeural", "uz-UZ-SardorNeural", "ru-RU-SvetlanaNeural"):
        try:
            comm = edge_tts.Communicate(text=text, voice=voice, rate="+5%")
            await comm.save(str(mp3_path))
            if mp3_path.exists() and mp3_path.stat().st_size > 500:
                return True
        except Exception:
            continue
    return False


async def build_real_video_mp4(
    topic: str,
    script_data: dict,
    photos: list[bytes],
    tmp_dir: Path,
) -> Path:
    remote_mp4 = await _try_remote_render(topic, script_data, photos, tmp_dir)
    if remote_mp4 and remote_mp4.exists():
        return remote_mp4
    rows = script_data.get("qatorlar") or _fallback_script(topic, 60)["qatorlar"]
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    segment_files: list[Path] = []

    for idx, r in enumerate(rows, 1):
        png_path = tmp_dir / f"scene_{idx:02d}.png"
        mp3_path = tmp_dir / f"voice_{idx:02d}.mp3"
        seg_mp4 = tmp_dir / f"seg_{idx:02d}.mp4"

        photo_b = photos[idx - 1] if photos and (idx - 1) < len(photos) else None
        _render_scene_png(r, idx, len(rows), photo_b, png_path)

        has_audio = await _synth_uzbek_tts(str(r.get("voice_over") or topic), mp3_path)

        if has_audio:
            cmd = [
                ffmpeg_exe, "-y",
                "-loop", "1", "-i", str(png_path),
                "-i", str(mp3_path),
                "-r", "12", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-threads", "1", "-tune", "stillimage", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k",
                "-shortest",
                str(seg_mp4),
            ]
        else:
            cmd = [
                ffmpeg_exe, "-y",
                "-loop", "1", "-t", "6", "-i", str(png_path),
                "-f", "lavfi", "-t", "6", "-i", "anullsrc=r=44100:cl=stereo",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest",
                str(seg_mp4),
            ]

        await asyncio.to_thread(subprocess.run, cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        segment_files.append(seg_mp4)

    concat_txt = tmp_dir / "concat.txt"
    concat_txt.write_text(
        "\n".join(f"file '{p.as_posix()}'" for p in segment_files),
        encoding="utf-8",
    )

    final_mp4 = tmp_dir / "video_dars.mp4"
    concat_cmd = [
        ffmpeg_exe, "-y",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-movflags", "+faststart",
        str(final_mp4),
    ]
    await asyncio.to_thread(subprocess.run, concat_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return final_mp4


def build_video_lesson_docs(
    topic: str,
    script_data: dict,
    docx_path: str,
    pptx_path: str,
    tmp_dir: Path,
) -> tuple[str, str]:
    remote_mp4 = await _try_remote_render(topic, script_data, photos, tmp_dir)
    if remote_mp4 and remote_mp4.exists():
        return remote_mp4
    rows = script_data.get("qatorlar") or _fallback_script(topic, 60)["qatorlar"]
    duration = script_data.get("davomiylik_soniya") or 60

    doc = Document()
    h = doc.add_heading(f"Video dars ssenariysi: {topic}", level=1)
    h.runs[0].font.size = Pt(18)
    doc.add_paragraph(f"Davomiyligi: {duration} soniya | Jami kadrlar: {len(rows)} ta")

    tbl = doc.add_table(rows=1, cols=4)
    tbl.style = "Table Grid"
    hdr = tbl.rows[0].cells
    hdr[0].text = "Vaqt"
    hdr[1].text = "Bosqich"
    hdr[2].text = "Kadr / Ekran matni"
    hdr[3].text = "Diktor matni (Voice-over)"

    for r in rows:
        c = tbl.add_row().cells
        c[0].text = str(r.get("vaqt", ""))
        c[1].text = str(r.get("bosqich", ""))
        c[2].text = f"Kadr: {r.get('kadr', '')}\nEkran: {r.get('ekran_matni', '')}"
        c[3].text = str(r.get("voice_over", ""))
    doc.save(docx_path)

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    for idx in range(1, len(rows) + 1):
        png_p = tmp_dir / f"scene_{idx:02d}.png"
        if png_p.exists():
            sl = prs.slides.add_slide(blank)
            sl.shapes.add_picture(str(png_p), Inches(0), Inches(0), width=Inches(13.333), height=Inches(7.5))
    prs.save(pptx_path)
    return docx_path, pptx_path


@video_lesson_router.message(F.text == "🎬 Video dars")
async def start_video_lesson(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(VideoLessonStates.waiting_topic)
    await message.answer(
        "🎬 <b>Ovozli Video Dars yaratish</b>\n\n"
        "Video dars mavzusini yozing (masalan: <i>Infilyatsiya nima va u qanday nazorat qilinadi?</i>):",
        parse_mode="HTML",
    )


@video_lesson_router.message(StateFilter(VideoLessonStates.waiting_topic), F.text)
async def video_lesson_topic(message: Message, state: FSMContext):
    topic = (message.text or "").strip()
    if topic.startswith("/") or topic == "🎬 Video dars":
        return
    await state.update_data(topic=topic)
    await state.set_state(VideoLessonStates.waiting_duration)
    await message.answer(
        "⏱ <b>Video dars davomiyligini tanlang:</b>",
        reply_markup=_duration_kb(),
        parse_mode="HTML",
    )


@video_lesson_router.callback_query(F.data.startswith("vidlesson:dur:"))
async def video_lesson_generate(call: CallbackQuery, state: FSMContext):
    await call.answer()
    duration = int(call.data.split(":")[-1])
    data = await state.get_data()
    topic = data.get("topic") or "Video dars"
    await state.clear()

    status = await call.message.edit_text(
        f"🎬 <b>Ovozli MP4 video dars tayyorlanmoqda...</b>\n"
        f"• Mavzu: <i>{topic}</i>\n"
        f"• O'zbekcha diktor ovozi + HD slaydlar + Pixabay rasmlar yig'ilmoqda (15–25 soniya)...",
        parse_mode="HTML",
    )

    try:
        from presentation.stock_media import fetch_pixabay_images_batch

        script_data = None
        try:
            import ai.extras.video_script as vs
            for fn_name in ("generate_video_script", "create_video_script"):
                fn = getattr(vs, fn_name, None)
                if callable(fn):
                    res = await fn(
                        mavzu=topic,
                        davomiylik=duration,
                        tahlil_json={"mavzu": topic},
                        konsepsiya_json={"uslub": "video_dars"},
                    )
                    if isinstance(res, dict) and res.get("qatorlar"):
                        script_data = res
                        break
        except Exception:
            script_data = None

        if not script_data:
            script_data = _fallback_script(topic, duration)

        rows_cnt = len(script_data.get("qatorlar") or [])
        photos = await fetch_pixabay_images_batch(topic, count=max(3, rows_cnt))

        tmp_dir = Path(tempfile.mkdtemp(prefix="video_lesson_"))
        mp4_file = await build_real_video_mp4(topic, script_data, photos, tmp_dir)

        docx_file = tmp_dir / "video_dars_ssenariy.docx"
        pptx_file = tmp_dir / "video_dars_slaydlar.pptx"
        await asyncio.to_thread(
            build_video_lesson_docs,
            topic,
            script_data,
            str(docx_file),
            str(pptx_file),
            tmp_dir,
        )

        await status.delete()
        await call.message.answer_video(
            FSInputFile(str(mp4_file)),
            caption=(
                f"🎬 <b>Video dars tayyor!</b>\n"
                f"📌 Mavzu: <b>{topic}</b>\n"
                f"🔊 O'zbekcha diktor ovozi va HD kadrlar bilan."
            ),
            parse_mode="HTML",
        )
        await call.message.answer_document(
            FSInputFile(str(docx_file)),
            caption="📝 Video dars ssenariysi va matni (<b>.docx</b>)",
            parse_mode="HTML",
        )
        await call.message.answer_document(
            FSInputFile(str(pptx_file)),
            caption="🎞 Video dars slayd-kadrlari (<b>.pptx</b>)",
            parse_mode="HTML",
        )
    except Exception as exc:
        await status.edit_text(f"❌ Video dars yaratishda xatolik: {exc}")




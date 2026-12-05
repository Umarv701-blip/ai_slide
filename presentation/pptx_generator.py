from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

THEMES: dict[str, dict[str, Any]] = {
    "navy": {
        "label": "To'q Ko'k Premium",
        "bg": RGBColor(9, 20, 44),
        "card": RGBColor(16, 34, 72),
        "accent": RGBColor(56, 189, 248),
        "gold": RGBColor(250, 204, 21),
        "text": RGBColor(248, 250, 252),
        "muted": RGBColor(148, 179, 218),
        "panel_bg": (15, 33, 70),
        "panel_card": (23, 46, 94),
        "c1": (56, 189, 248),
        "c2": (250, 204, 21),
    },
    "finance": {
        "label": "Biznes & Moliya",
        "bg": RGBColor(15, 23, 42),
        "card": RGBColor(25, 38, 60),
        "accent": RGBColor(16, 185, 129),
        "gold": RGBColor(110, 231, 183),
        "text": RGBColor(241, 245, 249),
        "muted": RGBColor(148, 163, 184),
        "panel_bg": (22, 34, 54),
        "panel_card": (31, 47, 74),
        "c1": (16, 185, 129),
        "c2": (56, 189, 248),
    },
    "minimal": {
        "label": "Zamonaviy Minimal",
        "bg": RGBColor(245, 247, 250),
        "card": RGBColor(255, 255, 255),
        "accent": RGBColor(37, 99, 235),
        "gold": RGBColor(29, 78, 216),
        "text": RGBColor(15, 23, 42),
        "muted": RGBColor(100, 116, 139),
        "panel_bg": (235, 240, 248),
        "panel_card": (255, 255, 255),
        "c1": (37, 99, 235),
        "c2": (99, 102, 241),
    },
    "academic": {
        "label": "Akademik & Ilmiy",
        "bg": RGBColor(26, 23, 21),
        "card": RGBColor(40, 36, 33),
        "accent": RGBColor(217, 119, 6),
        "gold": RGBColor(251, 191, 36),
        "text": RGBColor(250, 250, 249),
        "muted": RGBColor(180, 174, 168),
        "panel_bg": (36, 32, 29),
        "panel_card": (50, 45, 41),
        "c1": (217, 119, 6),
        "c2": (251, 191, 36),
    },
    "emerald": {
        "label": "Yashil & Tabiiy",
        "bg": RGBColor(11, 33, 27),
        "card": RGBColor(18, 52, 43),
        "accent": RGBColor(52, 211, 153),
        "gold": RGBColor(163, 230, 53),
        "text": RGBColor(240, 253, 244),
        "muted": RGBColor(134, 239, 172),
        "panel_bg": (16, 46, 38),
        "panel_card": (24, 64, 53),
        "c1": (52, 211, 153),
        "c2": (163, 230, 53),
    },
    "creative": {
        "label": "Kreativ & Dinamik",
        "bg": RGBColor(22, 13, 44),
        "card": RGBColor(37, 22, 72),
        "accent": RGBColor(236, 72, 153),
        "gold": RGBColor(192, 132, 252),
        "text": RGBColor(253, 244, 255),
        "muted": RGBColor(196, 181, 253),
        "panel_bg": (31, 18, 62),
        "panel_card": (46, 28, 88),
        "c1": (236, 72, 153),
        "c2": (168, 85, 247),
    },
}


def _load_font(size: int, bold: bool = False):
    candidates = (
        ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/calibrib.ttf", "arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/calibri.ttf", "arial.ttf"]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def _render_fast_visual(
    design_key: str,
    title: str,
    bullets: list[str],
    slide_index: int,
    cfg: dict[str, Any],
) -> bytes:
    w, h = 760, 520
    img = Image.new("RGB", (w, h), cfg["panel_bg"])
    draw = ImageDraw.Draw(img)

    c1 = cfg["c1"]
    c2 = cfg["c2"]
    is_light = design_key == "minimal"
    fg_main = (15, 23, 42) if is_light else (248, 250, 252)
    fg_sub = (71, 85, 105) if is_light else (186, 204, 232)

    draw.rounded_rectangle([16, 16, w - 16, h - 16], radius=24, fill=cfg["panel_card"], outline=c1, width=2)

    f_badge = _load_font(18, bold=True)
    f_head = _load_font(22, bold=True)
    f_body = _load_font(17, bold=False)

    # Yuqori qator: o'ngda aniq sig'adigan badge
    badge_txt = f"#{slide_index}"
    draw.rounded_rectangle([w - 110, 32, w - 34, 70], radius=12, fill=c1)
    draw.text((w - 88, 40), badge_txt, fill=(10, 20, 40) if not is_light else (255, 255, 255), font=f_badge)

    draw.text((38, 38), (title or "Bo'lim")[:36], fill=fg_main, font=f_head)

    mode = slide_index % 3
    if mode == 1:
        # Ko'rsatkich kartochkalari (metrics grid)
        metrics = [
            ("Asosiy ko'rsatkich", f"{65 + (slide_index * 7) % 30}%", c1),
            ("Samaradorlik", f"+{18 + (slide_index * 5) % 25}%", c2),
            ("Qamrov darajasi", f"{70 + (slide_index * 4) % 25}%", c1),
            ("Bosqichlar", f"{max(3, (slide_index % 6) + 2)} ta", c2),
        ]
        coords = [(38, 96), (392, 96), (38, 236), (392, 236)]
        for (lbl, val, col), (x0, y0) in zip(metrics, coords):
            draw.rounded_rectangle([x0, y0, x0 + 330, y0 + 118], radius=16, fill=cfg["panel_bg"], outline=col, width=2)
            draw.text((x0 + 18, y0 + 18), lbl, fill=fg_sub, font=f_body)
            draw.text((x0 + 18, y0 + 54), val, fill=col, font=_load_font(30, bold=True))
    elif mode == 2:
        # Gorizontal progress satrlari
        items = bullets[:3] if bullets else ["Tahlil", "Tizimlashtirish", "Natija"]
        for i, txt in enumerate(items):
            y0 = 104 + i * 116
            pct = 0.55 + 0.35 * abs(math.sin(slide_index * 0.8 + i))
            draw.text((38, y0), txt[:48], fill=fg_main, font=f_body)
            draw.rounded_rectangle([38, y0 + 34, w - 38, y0 + 62], radius=10, fill=cfg["panel_bg"])
            bar_w = int((w - 76) * pct)
            draw.rounded_rectangle([38, y0 + 34, 38 + max(60, bar_w), y0 + 62], radius=10, fill=c1 if i % 2 == 0 else c2)
            draw.text((w - 105, y0), f"{int(pct * 100)}%", fill=c2 if i % 2 == 0 else c1, font=f_badge)
    else:
        # Vertikal ustunlar
        base_y = 435
        for idx in range(5):
            ratio = 0.35 + 0.6 * abs(math.sin(slide_index * 0.65 + idx * 0.9))
            bh = int(260 * ratio)
            x0 = 56 + idx * 134
            y0 = base_y - bh
            col = c1 if idx % 2 == 0 else c2
            draw.rounded_rectangle([x0, y0, x0 + 96, base_y], radius=12, fill=col)
            draw.text((x0 + 18, y0 - 28), f"{int(ratio * 100)}%", fill=fg_main, font=f_badge)

    # Pastki qisqa izoh kartochkasi (och/to'q kontrast bilan)
    note_bg = (226, 232, 240) if is_light else (10, 20, 40)
    draw.rounded_rectangle([38, 452, w - 38, 492], radius=10, fill=note_bg)
    note_txt = (bullets[0] if bullets else cfg["label"])[:58]
    draw.text((52, 461), note_txt, fill=fg_sub, font=f_body)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def _normalize_slides(slides_data: Any) -> list[dict[str, Any]]:
    if isinstance(slides_data, dict):
        for key in ("slides", "items", "data"):
            if isinstance(slides_data.get(key), list):
                slides_data = slides_data[key]
                break
    if not isinstance(slides_data, list) or not slides_data:
        return [
            {
                "title": "Taqdimot",
                "subtitle": "Asosiy tahlil va xulosalar",
                "bullets": ["Mavzuning dolzarbligi", "Asosiy yo'nalishlar", "Amaliy xulosalar"],
            }
        ]
    normalized: list[dict[str, Any]] = []
    for i, item in enumerate(slides_data, start=1):
        if isinstance(item, dict):
            title = str(item.get("title") or item.get("heading") or f"{i}-slayd").strip()
            subtitle = str(item.get("subtitle") or item.get("lead") or "").strip()
            raw_bullets = item.get("bullets") or item.get("points") or item.get("content") or []
            if isinstance(raw_bullets, str):
                bullets = [b.strip("•- \t") for b in raw_bullets.splitlines() if b.strip()]
            elif isinstance(raw_bullets, list):
                bullets = [str(b).strip("•- \t") for b in raw_bullets if str(b).strip()]
            else:
                bullets = []
            normalized.append({"title": title, "subtitle": subtitle, "bullets": bullets[:5]})
        else:
            normalized.append({"title": f"{i}-slayd", "subtitle": "", "bullets": [str(item)]})
    return normalized


def build_pptx(
    slides_data: Any,
    output_path: str,
    design_key: str | None = None,
    template_path: str | None = None,
    theme: dict[str, Any] | None = None,
) -> str:
    key = (design_key or "navy").lower().strip()
    cfg = dict(THEMES.get(key, THEMES["navy"]))
    if isinstance(theme, dict):
        cfg.update(theme)

    prs = Presentation(template_path) if template_path else Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    items = _normalize_slides(slides_data)

    for idx, sl in enumerate(items, start=1):
        slide = prs.slides.add_slide(blank_layout)

        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = cfg["bg"]

        top_bar = slide.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(0.12))
        top_bar.fill.solid()
        top_bar.fill.fore_color.rgb = cfg["accent"]
        top_bar.line.fill.background()

        title_box = slide.shapes.add_textbox(Inches(0.65), Inches(0.42), Inches(6.5), Inches(1.1))
        tf_title = title_box.text_frame
        tf_title.word_wrap = True
        p0 = tf_title.paragraphs[0]
        p0.text = sl["title"]
        p0.font.size = Pt(28)
        p0.font.bold = True
        p0.font.color.rgb = cfg["text"]

        if sl.get("subtitle"):
            p_sub = tf_title.add_paragraph()
            p_sub.text = sl["subtitle"]
            p_sub.font.size = Pt(14)
            p_sub.font.color.rgb = cfg.get("gold", cfg["accent"])

        card = slide.shapes.add_shape(1, Inches(0.65), Inches(1.68), Inches(6.45), Inches(4.95))
        card.fill.solid()
        card.fill.fore_color.rgb = cfg["card"]
        card.line.color.rgb = cfg["accent"]
        card.line.width = Pt(1.25)

        tf_body = card.text_frame
        tf_body.word_wrap = True
        tf_body.margin_left = Inches(0.32)
        tf_body.margin_right = Inches(0.32)
        tf_body.margin_top = Inches(0.28)

        bullets = sl.get("bullets") or ["Asosiy ma'lumotlar tahlili"]
        for b_idx, b_text in enumerate(bullets):
            para = tf_body.paragraphs[0] if b_idx == 0 else tf_body.add_paragraph()
            para.text = f"▸ {b_text}"
            para.font.size = Pt(16)
            para.font.color.rgb = cfg["text"]
            para.space_after = Pt(10)

        png_bytes = _render_fast_visual(key, sl["title"], bullets, idx, cfg)
        slide.shapes.add_picture(
            io.BytesIO(png_bytes),
            Inches(7.35),
            Inches(1.68),
            width=Inches(5.32),
        )

        footer_box = slide.shapes.add_textbox(Inches(0.65), Inches(6.9), Inches(12.0), Inches(0.35))
        p_ft = footer_box.text_frame.paragraphs[0]
        p_ft.text = f"{cfg.get('label', key)}  •  {idx} / {len(items)}"
        p_ft.font.size = Pt(11)
        p_ft.font.color.rgb = cfg["muted"]

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    return str(out)


# ==================== 3D TAQDIMOT GENERATORI ====================
import io as _io3d
import math as _math3d
from PIL import Image as _Img3D, ImageDraw as _Draw3D, ImageFont as _Font3D
from pptx import Presentation as _Pres3D
from pptx.util import Inches as _Inches3D, Pt as _Pt3D
from pptx.dml.color import RGBColor as _RGB3D

_STYLE_PALETTES_3D = {
    "iso_neon": {"bg": (10, 15, 30), "card": (18, 28, 52), "c1": (0, 229, 255), "c2": (124, 77, 255), "text": (245, 248, 255), "muted": (175, 195, 225)},
    "glass_aurora": {"bg": (12, 22, 34), "card": (22, 38, 56), "c1": (52, 211, 153), "c2": (56, 189, 248), "text": (245, 252, 250), "muted": (180, 210, 215)},
    "royal_gold": {"bg": (18, 16, 24), "card": (32, 28, 42), "c1": (245, 197, 66), "c2": (217, 119, 6), "text": (252, 248, 238), "muted": (210, 198, 175)},
    "cyber_violet": {"bg": (16, 10, 32), "card": (30, 18, 56), "c1": (192, 132, 252), "c2": (244, 114, 182), "text": (250, 245, 255), "muted": (205, 185, 230)},
    "emerald_tech": {"bg": (8, 24, 22), "card": (15, 42, 38), "c1": (16, 185, 129), "c2": (163, 230, 53), "text": (242, 253, 248), "muted": (175, 215, 200)},
    "sunset_coral": {"bg": (26, 14, 22), "card": (44, 22, 36), "c1": (251, 113, 133), "c2": (251, 146, 60), "text": (255, 246, 244), "muted": (225, 190, 195)},
    "arctic_ice": {"bg": (14, 24, 38), "card": (25, 42, 64), "c1": (125, 211, 252), "c2": (165, 180, 252), "text": (246, 250, 255), "muted": (185, 205, 230)},
    "crimson_pro": {"bg": (24, 12, 16), "card": (42, 20, 28), "c1": (248, 113, 113), "c2": (250, 204, 21), "text": (255, 245, 246), "muted": (225, 188, 192)},
}

def _get_3d_palette(style_key: str) -> dict:
    return _STYLE_PALETTES_3D.get(style_key, _STYLE_PALETTES_3D["iso_neon"])

def _load_3d_fonts():
    for path in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return _Font3D.truetype(path, 22), _Font3D.truetype(path, 15), _Font3D.truetype(path, 14)
        except Exception:
            pass
    d = _Font3D.load_default()
    return d, d, d

def _draw_iso_cube(draw, cx, cy, size, c_top, c_left, c_right):
    dx = int(size * 0.86)
    dy = int(size * 0.5)
    top = [(cx, cy - size), (cx + dx, cy - dy), (cx, cy), (cx - dx, cy - dy)]
    left = [(cx - dx, cy - dy), (cx, cy), (cx, cy + size), (cx - dx, cy + dy)]
    right = [(cx, cy), (cx + dx, cy - dy), (cx + dx, cy + dy), (cx, cy + size)]
    draw.polygon(top, fill=c_top)
    draw.polygon(left, fill=c_left)
    draw.polygon(right, fill=c_right)

def _render_3d_slide_visual(style_key: str, title: str, bullets: list[str], idx: int) -> bytes:
    cfg = _get_3d_palette(style_key)
    w, h = 860, 520
    img = _Img3D.new("RGBA", (w, h), (*cfg["bg"], 255))
    draw = _Draw3D.Draw(img, "RGBA")
    f_title, f_sub, f_badge = _load_3d_fonts()

    # Orqa fon to'ri va nurli doira
    for gx in range(40, w, 48):
        draw.line([(gx, 30), (gx, h - 30)], fill=(*cfg["c1"], 18), width=1)
    for gy in range(30, h, 48):
        draw.line([(40, gy), (w - 40, gy)], fill=(*cfg["c2"], 18), width=1)

    draw.rounded_rectangle([24, 24, w - 24, h - 24], radius=22, fill=(*cfg["card"], 215), outline=(*cfg["c1"], 150), width=2)

    scene_type = (idx - 1) % 8
    c1, c2 = cfg["c1"], cfg["c2"]
    c_dark1 = (max(0, c1[0] - 60), max(0, c1[1] - 60), max(0, c1[2] - 60))
    c_dark2 = (max(0, c2[0] - 55), max(0, c2[1] - 55), max(0, c2[2] - 55))

    if scene_type == 0:
        # 1) Izometrik 3D kublar klasteri
        for k, (ox, oy, sz) in enumerate([(290, 265, 58), (430, 230, 74), (570, 275, 54), (430, 335, 62)]):
            _draw_iso_cube(draw, ox, oy, sz, (*c1, 235), (*c_dark1, 235), (*c2, 235))
    elif scene_type == 1:
        # 2) Bosqichli 3D zina (o'sish pog'onalari)
        for step in range(5):
            bx = 160 + step * 115
            bh = 75 + step * 42
            by = 390 - bh
            draw.polygon([(bx, by), (bx + 26, by - 18), (bx + 112, by - 18), (bx + 86, by)], fill=(*c1, 225))
            draw.rectangle([bx, by, bx + 86, 390], fill=(*c_dark1, 230), outline=(*c1, 180))
            draw.polygon([(bx + 86, by), (bx + 112, by - 18), (bx + 112, 372), (bx + 86, 390)], fill=(*c2, 220))
    elif scene_type == 2:
        # 3) 3D konsentrik halqa va markaziy yadro
        cx, cy = 430, 255
        for r, col in [(145, (*c2, 95)), (110, (*c1, 140)), (74, (*c2, 200)), (38, (*c1, 250))]:
            draw.ellipse([cx - r, cy - int(r * 0.68), cx + r, cy + int(r * 0.68)], outline=col, width=8)
        _draw_iso_cube(draw, cx, cy, 42, (*c1, 250), (*c_dark1, 250), (*c2, 250))
    elif scene_type == 3:
        # 4) Qatlamli 3D arxitektura plitalari
        for layer in range(4):
            ly = 145 + layer * 62
            poly = [(220, ly), (430, ly - 38), (640, ly), (430, ly + 38)]
            draw.polygon(poly, fill=(*(c1 if layer % 2 == 0 else c2), 195), outline=(255, 255, 255, 180))
    elif scene_type == 4:
        # 5) 3D Piramida pog'onalari
        cx = 430
        for level in range(4):
            w_half = 55 + level * 48
            y_top = 135 + level * 60
            y_bot = y_top + 48
            draw.polygon([(cx - w_half + 25, y_top), (cx + w_half - 25, y_top), (cx + w_half, y_bot), (cx - w_half, y_bot)],
                         fill=(*(c1 if level % 2 == 0 else c2), 220), outline=(255, 255, 255, 170))
    elif scene_type == 5:
        # 6) 3D ustunlar + o'sish trend chizig'i
        pts = []
        vals = [110, 155, 140, 205, 255]
        for i, v in enumerate(vals):
            bx = 165 + i * 115
            by = 390 - v
            draw.rectangle([bx, by, bx + 68, 390], fill=(*c1, 215))
            draw.polygon([(bx + 68, by), (bx + 88, by - 14), (bx + 88, 376), (bx + 68, 390)], fill=(*c2, 220))
            pts.append((bx + 34, by - 12))
        draw.line(pts, fill=(255, 235, 120, 250), width=5)
    elif scene_type == 6:
        # 7) 2x2 izometrik blok matritsa
        coords = [(310, 205), (530, 205), (310, 320), (530, 320)]
        for k, (mx, my) in enumerate(coords):
            _draw_iso_cube(draw, mx, my, 48, (*(c1 if k % 2 == 0 else c2), 235), (*c_dark1, 235), (*c_dark2, 235))
    else:
        # 8) 3D yo'l xaritasi tugunlari
        nodes = [(170, 310), (340, 215), (520, 300), (690, 195)]
        draw.line(nodes, fill=(*c1, 210), width=6)
        for nx, ny in nodes:
            _draw_iso_cube(draw, nx, ny, 36, (*c2, 245), (*c_dark2, 245), (*c1, 245))

    draw.rounded_rectangle([w - 158, 40, w - 58, 80], radius=12, fill=(*cfg["c2"], 240))
    draw.text((w - 140, 49), f"3D #{idx}", fill=(12, 18, 34, 255), font=f_badge)
    draw.text((50, 45), (title or "3D Modul")[:34], fill=(248, 250, 252, 255), font=f_title)

    draw.rounded_rectangle([50, 434, w - 60, 476], radius=12, fill=(9, 14, 30, 205), outline=(*cfg["c1"], 130), width=1)
    note = (bullets[0] if bullets else "3D vizual tahlil")[:62]
    draw.text((66, 444), note, fill=(226, 238, 255, 240), font=f_sub)

    buf = _io3d.BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=False)
    return buf.getvalue()

def _wrap_photo_in_3d_frame(photo_bytes: bytes, style_key: str, title: str, bullets: list[str], idx: int) -> bytes:
    cfg = _get_3d_palette(style_key)
    w, h = 860, 520
    img = _Img3D.new("RGBA", (w, h), (*cfg["bg"], 255))
    draw = _Draw3D.Draw(img, "RGBA")
    f_title, f_sub, f_badge = _load_3d_fonts()

    draw.rounded_rectangle([24, 24, w - 24, h - 24], radius=22, fill=(*cfg["card"], 220), outline=(*cfg["c1"], 160), width=2)
    draw.rounded_rectangle([64, 106, 812, 438], radius=18, fill=(*cfg["c2"], 95))
    draw.rounded_rectangle([56, 98, 804, 430], radius=18, fill=(*cfg["c1"], 120))

    try:
        photo = _Img3D.open(_io3d.BytesIO(photo_bytes)).convert("RGBA")
        photo = photo.resize((748, 332), _Img3D.Resampling.LANCZOS)
        mask = _Img3D.new("L", (748, 332), 0)
        _Draw3D.Draw(mask).rounded_rectangle([0, 0, 748, 332], radius=16, fill=255)
        img.paste(photo, (50, 92), mask)
        draw.rounded_rectangle([50, 92, 798, 424], radius=16, outline=(*cfg["c1"], 195), width=2)
    except Exception:
        return _render_3d_slide_visual(style_key, title, bullets, idx)

    draw.rounded_rectangle([w - 158, 40, w - 58, 80], radius=12, fill=(*cfg["c2"], 240))
    draw.text((w - 140, 49), f"3D #{idx}", fill=(12, 18, 34, 255), font=f_badge)
    draw.text((50, 45), (title or "3D Modul")[:34], fill=(248, 250, 252, 255), font=f_title)

    draw.rounded_rectangle([50, 434, w - 60, 476], radius=12, fill=(9, 14, 30, 205), outline=(*cfg["c1"], 130), width=1)
    note = (bullets[0] if bullets else "3D vizual tahlil")[:62]
    draw.text((66, 444), note, fill=(226, 238, 255, 240), font=f_sub)

    buf = _io3d.BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=False)
    return buf.getvalue()

def _normalize_3d_slides(slides_data):
    if isinstance(slides_data, dict):
        raw = slides_data.get("slides") or slides_data.get("slaydlar") or []
    elif isinstance(slides_data, list):
        raw = slides_data
    else:
        raw = []
    norm = []
    for i, item in enumerate(raw, 1):
        if isinstance(item, dict):
            title = str(item.get("title") or item.get("sarlavha") or f"{i}-slayd").strip()
            bullets = item.get("bullets") or item.get("bandlar") or item.get("points") or []
            if isinstance(bullets, str):
                bullets = [b.strip(" -•") for b in bullets.splitlines() if b.strip()]
            bullets = [str(b).strip() for b in bullets if str(b).strip()][:5]
            if not bullets:
                body = str(item.get("content") or item.get("matn") or "").strip()
                if body:
                    bullets = [s.strip() for s in body.split(".") if s.strip()][:4]
            norm.append({"title": title, "bullets": bullets or ["Asosiy tahlil va xulosalar"]})
        else:
            norm.append({"title": f"{i}-slayd", "bullets": [str(item)]})
    return norm or [{"title": "3D Taqdimot", "bullets": ["Asosiy ma'lumotlar"]}]

def build_3d_pptx(slides_data, output_path: str, style_key: str = "iso_neon", photos_bytes: list[bytes] | None = None) -> str:
    prs = _Pres3D()
    prs.slide_width = _Inches3D(13.333)
    prs.slide_height = _Inches3D(7.5)
    blank = prs.slide_layouts[6]
    cfg = _get_3d_palette(style_key)
    slides = _normalize_3d_slides(slides_data)

    for idx, sl in enumerate(slides, 1):
        slide = prs.slides.add_slide(blank)
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = _RGB3D(*cfg["bg"])

        # Sarlavha
        tb_title = slide.shapes.add_textbox(_Inches3D(0.65), _Inches3D(0.45), _Inches3D(6.2), _Inches3D(1.05))
        tf_t = tb_title.text_frame
        tf_t.word_wrap = True
        p_t = tf_t.paragraphs[0]
        p_t.text = f"{idx:02d}. {sl['title']}"
        p_t.font.size = _Pt3D(26)
        p_t.font.bold = True
        p_t.font.color.rgb = _RGB3D(*cfg["text"])

        # Chap ustun matnlari
        bullets = sl.get("bullets") or []
        tb_body = slide.shapes.add_textbox(_Inches3D(0.65), _Inches3D(1.65), _Inches3D(5.85), _Inches3D(5.2))
        tf_b = tb_body.text_frame
        tf_b.word_wrap = True
        for bi, b_text in enumerate(bullets):
            p = tf_b.paragraphs[0] if bi == 0 else tf_b.add_paragraph()
            p.text = f"▪  {b_text}"
            p.font.size = _Pt3D(17)
            p.font.color.rgb = _RGB3D(*cfg["muted"])
            p.space_after = _Pt3D(14)

        # O'ng ustun: 3D rasm (Pixabay foto ramkada yoki 8 xil 3D sahna)
        if photos_bytes and (idx - 1) < len(photos_bytes) and photos_bytes[idx - 1]:
            png_3d = _wrap_photo_in_3d_frame(photos_bytes[idx - 1], style_key, sl["title"], bullets, idx)
        else:
            png_3d = _render_3d_slide_visual(style_key, sl["title"], bullets, idx)

        slide.shapes.add_picture(_io3d.BytesIO(png_3d), _Inches3D(6.65), _Inches3D(1.25), width=_Inches3D(6.15))

    prs.save(output_path)
    return output_path

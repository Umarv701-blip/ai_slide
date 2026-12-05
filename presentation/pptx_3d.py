from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont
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


def _normalize_slides(slides_data: Any) -> list[dict[str, Any]]:
    if isinstance(slides_data, dict):
        for key in ("slides", "items", "data", "slaydlar"):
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
            title = str(item.get("title") or item.get("sarlavha") or item.get("heading") or f"{i}-slayd").strip()
            subtitle = str(item.get("subtitle") or item.get("ost_sarlavha") or item.get("lead") or "").strip()
            raw_bullets = (
                item.get("bullets")
                or item.get("tezislar")
                or item.get("points")
                or item.get("content")
                or []
            )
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


def _draw_3d_box(draw: ImageDraw.Draw, x: int, y: int, w_b: int, h_b: int, dx: int, dy: int, col_front, col_side, col_top):
    # Soya
    draw.polygon(
        [(x + 12, y + h_b + 12), (x + w_b + dx + 12, y + h_b - dy + 12), (x + w_b + dx + 12, y + h_b + 12), (x + 12, y + h_b + dy + 12)],
        fill=(0, 0, 0, 115),
    )
    # Yon 3D qirra
    draw.polygon(
        [(x + w_b, y), (x + w_b + dx, y - dy), (x + w_b + dx, y + h_b - dy), (x + w_b, y + h_b)],
        fill=col_side,
    )
    # Ustki 3D qirra
    draw.polygon(
        [(x, y), (x + dx, y - dy), (x + w_b + dx, y - dy), (x + w_b, y)],
        fill=col_top,
    )
    # Old yuza
    draw.rounded_rectangle([x, y, x + w_b, y + h_b], radius=10, fill=col_front, outline=(255, 255, 255, 90), width=1)


def _render_3d_slide_visual(style_key: str, title: str, bullets: list[str], idx: int) -> bytes:
    w, h = 860, 560
    palettes = {
        "iso_neon": {
            "bg": (8, 11, 30),
            "layer_back": (19, 26, 62),
            "layer_mid": (29, 41, 95),
            "c1": (56, 189, 248),
            "c2": (192, 132, 252),
            "c3": (52, 211, 153),
        },
        "space_3d": {
            "bg": (6, 13, 33),
            "layer_back": (13, 27, 60),
            "layer_mid": (19, 43, 90),
            "c1": (96, 165, 250),
            "c2": (250, 204, 21),
            "c3": (45, 212, 191),
        },
        "glass_arch": {
            "bg": (15, 19, 29),
            "layer_back": (28, 34, 50),
            "layer_mid": (42, 51, 74),
            "c1": (251, 146, 60),
            "c2": (56, 189, 248),
            "c3": (244, 114, 182),
        },
    }
    cfg = palettes.get(style_key, palettes["iso_neon"])

    img = Image.new("RGBA", (w, h), (*cfg["bg"], 255))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow, "RGBA")
    gdraw.ellipse([w - 350, -75, w + 85, 320], fill=(*cfg["c1"], 82))
    gdraw.ellipse([-85, h - 275, 325, h + 115], fill=(*cfg["c2"], 72))
    glow = glow.filter(ImageFilter.GaussianBlur(34))
    img = Image.alpha_composite(img, glow)

    draw = ImageDraw.Draw(img, "RGBA")
    f_badge = _load_font(18, bold=True)
    f_title = _load_font(21, bold=True)
    f_sub = _load_font(16, bold=False)
    f_big = _load_font(28, bold=True)

    # 3D chuqurlik ramkalari
    draw.rounded_rectangle([42, 38, w - 22, h - 22], radius=24, fill=(*cfg["layer_back"], 175), outline=(*cfg["c1"], 85), width=2)
    draw.rounded_rectangle([24, 22, w - 40, h - 38], radius=24, fill=(*cfg["layer_mid"], 220), outline=(*cfg["c1"], 165), width=2)

    # Badge o'ng yuqorida aniq joylashadi
    draw.rounded_rectangle([w - 158, 40, w - 58, 80], radius=12, fill=(*cfg["c2"], 240))
    draw.text((w - 140, 49), f"3D #{idx}", fill=(12, 18, 34, 255), font=f_badge)
    draw.text((50, 45), (title or "3D Modul")[:34], fill=(248, 250, 252, 255), font=f_title)

    # Har bir slaydda (1..8) MUTLAQO HAR XIL 3D sahna!
    scene = ((idx - 1) % 8) + 1

    if scene == 1:
        # 1) Hajmli 3D kublar arxipelagi
        boxes = [
            (95, 225, 86, 125, cfg["c1"], cfg["c3"]),
            (255, 165, 96, 185, cfg["c2"], cfg["c1"]),
            (435, 205, 88, 145, cfg["c3"], cfg["c2"]),
            (605, 140, 96, 210, cfg["c1"], cfg["c2"]),
        ]
        for bx, by, bw, bh, cf, cs in boxes:
            _draw_3d_box(draw, bx, by, bw, bh, 22, 16, (*cf, 235), (*cs, 185), (255, 255, 255, 165))
            draw.text((bx + 18, by - 36), f"{40 + ((idx * 11 + bx) % 55)}%", fill=(255, 255, 255, 245), font=f_badge)

    elif scene == 2:
        # 2) 3D bosqichli pog'ona (5 bosqichli rivojlanish zinapoyasi)
        for i in range(5):
            sw = 108
            sh = 52 + i * 36
            x0 = 78 + i * 132
            y0 = 408 - sh
            cf = cfg["c1"] if i % 2 == 0 else cfg["c2"]
            cs = cfg["c3"] if i % 2 == 0 else cfg["c1"]
            _draw_3d_box(draw, x0, y0, sw, sh, 18, 13, (*cf, 235), (*cs, 180), (255, 255, 255, 150))
            draw.text((x0 + 22, y0 - 34), f"B-{i+1}", fill=(255, 255, 255, 240), font=f_badge)

    elif scene == 3:
        # 3) 3D hajmli halqa (3D Donut) + 3 ta ko'rsatkich kartasi
        cx, cy = 275, 265
        for d in range(18, 0, -2):
            draw.pieslice([cx - 135, cy - 108 + d, cx + 135, cy + 108 + d], 0, 140, fill=(14, 24, 52, 220))
            draw.pieslice([cx - 135, cy - 108 + d, cx + 135, cy + 108 + d], 140, 260, fill=(32, 18, 64, 220))
            draw.pieslice([cx - 135, cy - 108 + d, cx + 135, cy + 108 + d], 260, 360, fill=(14, 48, 44, 220))
        draw.pieslice([cx - 135, cy - 108, cx + 135, cy + 108], 0, 140, fill=(*cfg["c1"], 240))
        draw.pieslice([cx - 135, cy - 108, cx + 135, cy + 108], 140, 260, fill=(*cfg["c2"], 240))
        draw.pieslice([cx - 135, cy - 108, cx + 135, cy + 108], 260, 360, fill=(*cfg["c3"], 240))
        draw.ellipse([cx - 66, cy - 52, cx + 66, cy + 52], fill=(*cfg["layer_mid"], 255))
        draw.text((cx - 34, cy - 16), f"{72 + (idx * 3) % 25}%", fill=(255, 255, 255, 250), font=f_title)
        cards = [("Strategik ulush", f"{38 + idx * 2}%", cfg["c1"]), ("Amaliy samaradorlik", f"{34 + idx}%", cfg["c2"]), ("Qo'shimcha resurs", f"{28 - (idx % 10)}%", cfg["c3"])]
        for k, (lbl, val, col) in enumerate(cards):
            yk = 142 + k * 92
            draw.rounded_rectangle([460, yk, 765, yk + 74], radius=14, fill=(10, 16, 36, 205), outline=(*col, 215), width=2)
            draw.text((478, yk + 12), lbl, fill=(215, 228, 248, 235), font=f_sub)
            draw.text((478, yk + 38), val, fill=(*col, 255), font=f_title)

    elif scene == 4:
        # 4) 3D izometrik qatlamli plitalar (3D Stack)
        cx = 415
        layers = [
            (340, cfg["c3"], "III BOSQICH: AMALIY NATIJA"),
            (262, cfg["c2"], "II BOSQICH: MEXANIZM VA TIZIM"),
            (184, cfg["c1"], "I BOSQICH: NAZARIY ASOS"),
        ]
        for py, col, txt in layers:
            sh = [(cx, py - 42 + 14), (cx + 245, py + 14), (cx, py + 48 + 14), (cx - 245, py + 14)]
            poly = [(cx, py - 42), (cx + 245, py), (cx, py + 48), (cx - 245, py)]
            draw.polygon(sh, fill=(0, 0, 0, 120))
            draw.polygon(poly, fill=(*col, 220), outline=(255, 255, 255, 215))
            draw.text((cx - 115, py - 10), txt, fill=(10, 16, 34, 255), font=f_badge)

    elif scene == 5:
        # 5) 3D piramida / ierarxiya bloklari
        cx = 415
        tiers = [
            ([(cx, 112), (cx + 95, 194), (cx - 95, 194)], cfg["c2"], "ASOSIY MAQSAD"),
            ([(cx - 102, 204), (cx + 102, 204), (cx + 180, 296), (cx - 180, 296)], cfg["c1"], "YO'NALISHLAR"),
            ([(cx - 188, 306), (cx + 188, 306), (cx + 265, 400), (cx - 265, 400)], cfg["c3"], "AMALIY SAMARA"),
        ]
        for poly, col, lbl in tiers:
            draw.polygon([(x + 10, y + 10) for x, y in poly], fill=(0, 0, 0, 115))
            draw.polygon(poly, fill=(*col, 225), outline=(255, 255, 255, 185))
            ay = sum(y for _, y in poly) // len(poly)
            draw.text((cx - len(lbl) * 5, ay - 9), lbl, fill=(10, 16, 34, 255), font=f_badge)

    elif scene == 6:
        # 6) 3D ustunlar + yuqori trend chizig'i va tugunlar
        base_y = 405
        pts = []
        for i in range(4):
            ratio = 0.35 + 0.58 * abs(math.sin(idx * 0.9 + i * 1.25))
            bh = int(205 * ratio)
            x0 = 92 + i * 172
            y0 = base_y - bh
            cf = cfg["c1"] if i % 2 == 0 else cfg["c2"]
            _draw_3d_box(draw, x0, y0, 92, bh, 20, 14, (*cf, 235), (*cfg["c3"], 185), (255, 255, 255, 150))
            pts.append((x0 + 46, y0 - 24))
            draw.text((x0 + 20, y0 - 46), f"{int(ratio * 100)}%", fill=(255, 255, 255, 245), font=f_badge)
        if len(pts) >= 2:
            draw.line(pts, fill=(*cfg["c2"], 235), width=4)
            for px, py in pts:
                draw.ellipse([px - 8, py - 8, px + 8, py + 8], fill=(255, 255, 255, 255))

    elif scene == 7:
        # 7) 3D shisha panellar (2x2 matritsa / 4 ta 3D kartochka)
        coords = [(85, 125), (445, 125), (85, 270), (445, 270)]
        cols = [cfg["c1"], cfg["c2"], cfg["c3"], cfg["c1"]]
        for k, ((x0, y0), col) in enumerate(zip(coords, cols)):
            x1, y1 = x0 + 325, y0 + 118
            draw.rounded_rectangle([x0 + 10, y0 + 10, x1 + 10, y1 + 10], radius=16, fill=(0, 0, 0, 105))
            draw.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=(255, 255, 255, 24), outline=(*col, 220), width=2)
            draw.rounded_rectangle([x0 + 16, y0 + 18, x0 + 26, y1 - 18], radius=5, fill=(*col, 240))
            val_txt = f"{50 + ((idx * 7 + k * 13) % 48)}%"
            draw.text((x0 + 44, y0 + 22), val_txt, fill=(255, 255, 255, 250), font=f_big)
            sub_t = (bullets[k % len(bullets)] if bullets else f"Ko'rsatkich {k+1}")[:28]
            draw.text((x0 + 44, y0 + 66), sub_t, fill=(215, 228, 248, 230), font=f_sub)

    else:
        # 8) 3D gorizontal yo'l xaritasi / oqim tugunlari
        nodes = [(130, 185, cfg["c1"], "01"), (330, 295, cfg["c2"], "02"), (530, 185, cfg["c3"], "03"), (700, 295, cfg["c1"], "04")]
        draw.line([(nx, ny) for nx, ny, _, _ in nodes], fill=(255, 255, 255, 120), width=5)
        for nx, ny, col, num in nodes:
            draw.ellipse([nx - 42, ny - 34, nx + 50, ny + 48], fill=(0, 0, 0, 115))
            draw.ellipse([nx - 44, ny - 44, nx + 44, ny + 44], fill=(*col, 235), outline=(255, 255, 255, 210), width=2)
            draw.text((nx - 16, ny - 14), num, fill=(10, 16, 34, 255), font=f_title)

    draw.rounded_rectangle([50, 434, w - 60, 476], radius=12, fill=(9, 14, 30, 195), outline=(*cfg["c1"], 120), width=1)
    note = (bullets[0] if bullets else "Hajmli 3D vizual tahlil")[:62]
    draw.text((66, 444), note, fill=(226, 238, 255, 240), font=f_sub)

    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def build_3d_pptx(slides_data: Any, output_path: str, style_key: str = "iso_neon") -> str:
    style_meta = {
        "iso_neon": ("Izometrik Neon 3D", RGBColor(10, 14, 34), RGBColor(20, 28, 64), RGBColor(56, 189, 248), RGBColor(168, 85, 247)),
        "space_3d": ("Kosmik Chuqurlik 3D", RGBColor(7, 15, 36), RGBColor(15, 30, 66), RGBColor(96, 165, 250), RGBColor(250, 204, 21)),
        "glass_arch": ("Arxitektura & Shisha 3D", RGBColor(18, 22, 32), RGBColor(32, 39, 58), RGBColor(251, 146, 60), RGBColor(56, 189, 248)),
    }
    label, bg_rgb, card_rgb, acc_rgb, sec_rgb = style_meta.get(style_key, style_meta["iso_neon"])

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    items = _normalize_slides(slides_data)

    for idx, sl in enumerate(items, start=1):
        slide = prs.slides.add_slide(blank)
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = bg_rgb

        top_bar = slide.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(0.14))
        top_bar.fill.solid()
        top_bar.fill.fore_color.rgb = acc_rgb
        top_bar.line.fill.background()

        # Juft slaydlarda matn o'ngda, rasm chapda (maket bir xil bo'lib qolmasligi uchun)
        flip = (idx % 2 == 0)
        text_x = Inches(6.95) if flip else Inches(0.65)
        img_x = Inches(0.65) if flip else Inches(6.95)

        tbox = slide.shapes.add_textbox(text_x, Inches(0.4), Inches(5.75), Inches(1.15))
        tf = tbox.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        p0.text = sl["title"]
        p0.font.size = Pt(27)
        p0.font.bold = True
        p0.font.color.rgb = RGBColor(248, 250, 252)

        if sl.get("subtitle"):
            ps = tf.add_paragraph()
            ps.text = sl["subtitle"]
            ps.font.size = Pt(14)
            ps.font.color.rgb = sec_rgb

        shadow = slide.shapes.add_shape(1, text_x + Inches(0.1), Inches(1.78), Inches(5.75), Inches(4.9))
        shadow.fill.solid()
        shadow.fill.fore_color.rgb = RGBColor(4, 7, 18)
        shadow.line.fill.background()

        card = slide.shapes.add_shape(1, text_x, Inches(1.66), Inches(5.75), Inches(4.9))
        card.fill.solid()
        card.fill.fore_color.rgb = card_rgb
        card.line.color.rgb = acc_rgb
        card.line.width = Pt(1.5)

        tbf = card.text_frame
        tbf.word_wrap = True
        tbf.margin_left = Inches(0.3)
        tbf.margin_right = Inches(0.3)
        tbf.margin_top = Inches(0.28)

        bullets = sl.get("bullets") or ["Hajmli 3D tahlil va asosiy tezislar"]
        for b_i, b_txt in enumerate(bullets):
            para = tbf.paragraphs[0] if b_i == 0 else tbf.add_paragraph()
            para.text = f"🧊 {b_txt}"
            para.font.size = Pt(16)
            para.font.color.rgb = RGBColor(241, 245, 249)
            para.space_after = Pt(10)

        png_3d = _render_3d_slide_visual(style_key, sl["title"], bullets, idx)
        slide.shapes.add_picture(io.BytesIO(png_3d), img_x, Inches(1.66), width=Inches(5.72))

        ft = slide.shapes.add_textbox(Inches(0.65), Inches(6.9), Inches(12.0), Inches(0.35))
        pft = ft.text_frame.paragraphs[0]
        pft.text = f"3D Taqdimot • {label}  •  {idx} / {len(items)}"
        pft.font.size = Pt(11)
        pft.font.color.rgb = RGBColor(148, 179, 218)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    return str(out)

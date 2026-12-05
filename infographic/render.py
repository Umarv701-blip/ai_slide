from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont

from presentation.themes import ensure_contrasting_text, normalize_hex, select_theme

CANVAS_WIDTH = 1080


def _hex_rgb(hex_str: str, fallback: str = "#1E3A8A") -> tuple[int, int, int]:
    clean = normalize_hex(hex_str, fallback).lstrip("#")
    return (int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16))


def _load_text_font(font_name: str, size: int, bold: bool = False) -> ImageFont.ImageFont:
    name_low = (font_name or "").strip().lower()
    win_map: dict[str, tuple[str, str]] = {
        "calibri": ("C:/Windows/Fonts/calibri.ttf", "C:/Windows/Fonts/calibrib.ttf"),
        "arial": ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        "segoe ui": ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
        "georgia": ("C:/Windows/Fonts/georgia.ttf", "C:/Windows/Fonts/georgiab.ttf"),
        "cambria": ("C:/Windows/Fonts/cambria.ttc", "C:/Windows/Fonts/cambriab.ttf"),
        "times new roman": ("C:/Windows/Fonts/times.ttf", "C:/Windows/Fonts/timesbd.ttf"),
    }
    candidates: list[str] = []
    if name_low in win_map:
        reg_p, bold_p = win_map[name_low]
        candidates.append(bold_p if bold else reg_p)
        candidates.append(reg_p)
    candidates.extend(
        [
            "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _load_emoji_font(size: int) -> ImageFont.ImageFont | None:
    emoji_paths = [
        "C:/Windows/Fonts/seguiemj.ttf",
        "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
    ]
    for path in emoji_paths:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    return None


def _wrap_text_to_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    words = (text or "").strip().split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for w in words[1:]:
        candidate = f"{current} {w}"
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = w
    lines.append(current)
    return lines


def _fit_wrapped_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_family: str,
    max_width: int,
    max_height: int,
    start_size: int = 24,
    min_size: int = 14,
    bold: bool = False,
) -> tuple[list[str], ImageFont.ImageFont]:
    for sz in range(start_size, min_size - 1, -1):
        font = _load_text_font(font_family, sz, bold=bold)
        lines = _wrap_text_to_width(draw, text, font, max_width)
        line_h = int(sz * 1.35)
        if len(lines) * line_h <= max_height:
            return lines, font
    fallback_font = _load_text_font(font_family, min_size, bold=bold)
    return _wrap_text_to_width(draw, text, fallback_font, max_width), fallback_font


def _render_chart_image(
    chart_type: str,
    chart_data: list[dict[str, Any]],
    bg_hex: str,
    primary_hex: str,
    accent_hex: str,
    text_hex: str,
    width_px: int = 440,
    height_px: int = 230,
) -> Image.Image | None:
    if not chart_data or chart_type in ("yoq", "karta"):
        return None

    labels = [str(d.get("nomi") or "")[:18] for d in chart_data]
    values = [float(d.get("qiymat") or 0.0) for d in chart_data]
    if not labels or not values:
        return None

    fig, ax = plt.subplots(figsize=(width_px / 100.0, height_px / 100.0), dpi=100)
    fig.patch.set_facecolor(bg_hex)
    ax.set_facecolor(bg_hex)

    if chart_type == "doira":
        colors = [primary_hex, accent_hex, "#0284C7", "#16A34A", "#D97706", "#7C3AED"]
        ax.pie(values, labels=labels, autopct="%1.0f%%", colors=colors[: len(values)], textprops={"color": text_hex, "fontsize": 9})
    elif chart_type == "chiziqli":
        ax.plot(labels, values, marker="o", color=primary_hex, linewidth=2.2)
        ax.grid(True, linestyle="--", alpha=0.3)
        ax.tick_params(colors=text_hex, labelsize=8)
    else:
        bar_colors = [primary_hex if i % 2 == 0 else accent_hex for i in range(len(values))]
        ax.bar(labels, values, color=bar_colors, width=0.55)
        ax.tick_params(axis="x", colors=text_hex, labelsize=8, rotation=15)
        ax.tick_params(axis="y", colors=text_hex, labelsize=8)
        ax.grid(axis="y", linestyle="--", alpha=0.3)

    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_color(text_hex)
    ax.spines["bottom"].set_color(text_hex)

    fig.tight_layout(pad=0.6)
    buf = io.BytesIO()
    fig.savefig(buf, format="PNG", facecolor=bg_hex)
    plt.close(fig)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def _draw_icon_circle(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    radius: int,
    circle_fill: tuple[int, int, int],
    border_color: tuple[int, int, int],
    emoji_str: str,
    fallback_char: str,
    text_color: tuple[int, int, int],
) -> None:
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=circle_fill, outline=border_color, width=3)
    emoji_font = _load_emoji_font(int(radius * 1.05))
    if emoji_font is not None and emoji_str:
        try:
            bbox = draw.textbbox((0, 0), emoji_str, font=emoji_font)
            ew = bbox[2] - bbox[0]
            eh = bbox[3] - bbox[1]
            if ew > 0 and eh > 0:
                draw.text((cx - ew / 2, cy - eh / 2 - 2), emoji_str, font=emoji_font)
                return
        except Exception:
            pass

    inner_r = max(8, radius // 2)
    draw.polygon(
        [(cx, cy - inner_r), (cx + inner_r, cy), (cx, cy + inner_r), (cx - inner_r, cy)],
        fill=border_color,
    )
    fb_font = _load_text_font("Arial", 16, bold=True)
    ch = (fallback_char or "#")[:1].upper()
    bbox = draw.textbbox((0, 0), ch, font=fb_font)
    draw.text((cx - (bbox[2] - bbox[0]) / 2, cy - (bbox[3] - bbox[1]) / 2), ch, fill=text_color, font=fb_font)


def render_infographic(
    data: dict[str, Any],
    output_png_path: str | Path = "infografika.png",
    output_pdf_path: str | Path | None = None,
    theme: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """7 blokli vertikal infografikani (1080 px kenglik) PNG va PDF formatlarida chizadi."""
    active_theme = theme if isinstance(theme, dict) and isinstance(theme.get("ranglar"), dict) else (
        data.get("theme") if isinstance(data.get("theme"), dict) and isinstance(data["theme"].get("ranglar"), dict) else select_theme("ilmiy")
    )
    ranglar = active_theme["ranglar"]
    shriftlar = active_theme.get("shriftlar") if isinstance(active_theme.get("shriftlar"), dict) else {}

    fon_hex = normalize_hex(ranglar.get("fon"), "#FFFFFF")
    matn_hex = ensure_contrasting_text(normalize_hex(ranglar.get("matn"), "#0F172A"), fon_hex, min_ratio=4.5)
    asosiy_hex = normalize_hex(ranglar.get("asosiy"), "#1E3A8A")
    urgu_hex = normalize_hex(ranglar.get("urgu"), "#0284C7")
    ikkilamchi_hex = normalize_hex(ranglar.get("ikkilamchi"), "#64748B")

    bg_rgb = _hex_rgb(fon_hex, "#FFFFFF")
    text_rgb = _hex_rgb(matn_hex, "#0F172A")
    primary_rgb = _hex_rgb(asosiy_hex, "#1E3A8A")
    accent_rgb = _hex_rgb(urgu_hex, "#0284C7")
    secondary_rgb = _hex_rgb(ikkilamchi_hex, "#64748B")

    header_text_hex = ensure_contrasting_text("#FFFFFF", asosiy_hex, min_ratio=4.5)
    header_text_rgb = _hex_rgb(header_text_hex, "#FFFFFF")

    title_font_name = str(shriftlar.get("sarlavha") or "Segoe UI")
    body_font_name = str(shriftlar.get("matn") or "Calibri")

    main_title = str(data.get("sarlavha") or data.get("mavzu") or "Infografika").strip()
    blocks = data.get("bloklar") if isinstance(data.get("bloklar"), list) else []

    header_h = 150
    block_h = 330
    gap = 20
    footer_h = 70
    total_h = header_h + max(1, len(blocks)) * (block_h + gap) + footer_h

    canvas = Image.new("RGB", (CANVAS_WIDTH, total_h), color=bg_rgb)
    draw = ImageDraw.Draw(canvas)

    draw.rectangle([0, 0, CANVAS_WIDTH, header_h], fill=primary_rgb)
    top_title_lines, top_title_font = _fit_wrapped_lines(
        draw=draw,
        text=main_title,
        font_family=title_font_name,
        max_width=CANVAS_WIDTH - 80,
        max_height=110,
        start_size=38,
        min_size=24,
        bold=True,
    )
    cur_y = 24
    for line in top_title_lines:
        bbox = draw.textbbox((0, 0), line, font=top_title_font)
        lw = bbox[2] - bbox[0]
        draw.text(((CANVAS_WIDTH - lw) / 2, cur_y), line, fill=header_text_rgb, font=top_title_font)
        cur_y += int(top_title_font.size * 1.3) if hasattr(top_title_font, "size") else 42

    cur_y = header_h + gap

    for idx, blk in enumerate(blocks, start=1):
        if not isinstance(blk, dict):
            continue

        bx0 = 36
        bx1 = CANVAS_WIDTH - 36
        by0 = cur_y
        by1 = by0 + block_h

        draw.rectangle([bx0, by0, bx1, by1], fill=bg_rgb, outline=secondary_rgb, width=2)

        ribbon_h = 54
        ribbon_color = primary_rgb if idx % 2 == 1 else accent_rgb
        ribbon_hex = asosiy_hex if idx % 2 == 1 else urgu_hex
        ribbon_fg_rgb = _hex_rgb(ensure_contrasting_text("#FFFFFF", ribbon_hex, min_ratio=4.5), "#FFFFFF")
        draw.rectangle([bx0, by0, bx1, by0 + ribbon_h], fill=ribbon_color)

        b_title = str(blk.get("sarlavha") or f"{idx}-blok").strip()
        r_font = _load_text_font(title_font_name, 24, bold=True)
        draw.text((bx0 + 20, by0 + 12), f"{idx}. {b_title}", fill=ribbon_fg_rgb, font=r_font)

        icon_cx = bx0 + 78
        icon_cy = by0 + ribbon_h + 76
        _draw_icon_circle(
            draw=draw,
            cx=icon_cx,
            cy=icon_cy,
            radius=42,
            circle_fill=bg_rgb,
            border_color=ribbon_color,
            emoji_str=str(blk.get("ikonka_emoji") or ""),
            fallback_char=b_title,
            text_color=text_rgb,
        )

        chart_img = _render_chart_image(
            chart_type=str(blk.get("grafik_turi") or "yoq"),
            chart_data=blk.get("grafik_malumot") if isinstance(blk.get("grafik_malumot"), list) else [],
            bg_hex=fon_hex,
            primary_hex=asosiy_hex,
            accent_hex=urgu_hex,
            text_hex=matn_hex,
            width_px=380,
            height_px=220,
        )

        text_left = bx0 + 140
        text_right = (bx1 - 410) if chart_img is not None else (bx1 - 24)
        text_max_w = max(220, text_right - text_left)

        facts_list = blk.get("faktlar") if isinstance(blk.get("faktlar"), list) else []
        short_desc = str(blk.get("qisqa_matn") or "").strip()
        combined_lines_text = "\n".join([f"• {str(f).strip()}" for f in facts_list if str(f).strip()] + ([short_desc] if short_desc else []))

        wrapped_body, body_font = _fit_wrapped_lines(
            draw=draw,
            text=combined_lines_text,
            font_family=body_font_name,
            max_width=text_max_w,
            max_height=block_h - ribbon_h - 32,
            start_size=22,
            min_size=14,
            bold=False,
        )

        ty = by0 + ribbon_h + 16
        step_h = int((body_font.size if hasattr(body_font, "size") else 18) * 1.32)
        for wline in wrapped_body:
            if ty + step_h > by1 - 12:
                break
            draw.text((text_left, ty), wline, fill=text_rgb, font=body_font)
            ty += step_h

        if chart_img is not None:
            canvas.paste(chart_img, (bx1 - 396, by0 + ribbon_h + 18))

        cur_y += block_h + gap

    png_out = Path(output_png_path)
    png_out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(png_out), format="PNG")

    if output_pdf_path is not None:
        pdf_out = Path(output_pdf_path)
    else:
        pdf_out = png_out.with_suffix(".pdf")
    pdf_out.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(str(pdf_out), format="PDF")

    return str(png_out), str(pdf_out)

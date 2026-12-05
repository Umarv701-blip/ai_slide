# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\crossword\render.py
from __future__ import annotations

from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Inches, Pt
from PIL import Image, ImageDraw, ImageFont


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibrib.ttf" if bold else "C:/Windows/Fonts/calibri.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def render_crossword_image(
    layout_data: dict[str, Any],
    output_path: str | Path,
    show_answers: bool = False,
    title: str = "Krossvord",
    cell_size: int = 46,
) -> str:
    """
    Krossvord panjarasini (bo'sh yoki javoblar kaliti) va pastida Gorizontal/Vertikal savollar
    ro'yxatini bitta PNG rasmga chizadi.
    """
    rows = int(layout_data.get("qatorlar") or 1)
    cols = int(layout_data.get("ustunlar") or 1)
    cells: dict[tuple[int, int], str] = layout_data.get("kataklar") or {}
    numbers: dict[tuple[int, int], int] = layout_data.get("raqamlar") or {}
    savollar = layout_data.get("savollar") if isinstance(layout_data.get("savollar"), dict) else {}
    h_list = savollar.get("Gorizontal") if isinstance(savollar.get("Gorizontal"), list) else []
    v_list = savollar.get("Vertikal") if isinstance(savollar.get("Vertikal"), list) else []

    margin_x = 36
    top_header = 64
    grid_w = cols * cell_size
    grid_h = rows * cell_size

    clue_lines: list[tuple[str, bool]] = [
        ("Gorizontal:", True),
    ]
    for item in h_list:
        clue_lines.append((f"  {item.get('raqam')}. {item.get('savol')}", False))
    clue_lines.append(("", False))
    clue_lines.append(("Vertikal:", True))
    for item in v_list:
        clue_lines.append((f"  {item.get('raqam')}. {item.get('savol')}", False))

    line_height = 24
    clues_h = len(clue_lines) * line_height + 40
    img_w = max(grid_w + margin_x * 2, 680)
    img_h = top_header + grid_h + clues_h

    img = Image.new("RGB", (img_w, img_h), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    title_font = _load_font(24, bold=True)
    num_font = _load_font(max(11, cell_size // 4), bold=True)
    letter_font = _load_font(max(16, int(cell_size * 0.52)), bold=True)
    clue_font = _load_font(16, bold=False)
    clue_bold_font = _load_font(16, bold=True)

    header_label = f"{title} — Javoblar kaliti" if show_answers else title
    draw.text((margin_x, 18), header_label, fill=(15, 23, 42), font=title_font)

    grid_offset_x = (img_w - grid_w) // 2
    grid_offset_y = top_header

    for r in range(rows):
        for c in range(cols):
            ch = cells.get((r, c))
            if ch is None:
                continue
            x0 = grid_offset_x + c * cell_size
            y0 = grid_offset_y + r * cell_size
            x1 = x0 + cell_size
            y1 = y0 + cell_size

            fill_col = (239, 246, 255) if show_answers else (255, 255, 255)
            draw.rectangle([x0, y0, x1, y1], fill=fill_col, outline=(15, 23, 42), width=2)

            num_val = numbers.get((r, c))
            if num_val is not None:
                draw.text((x0 + 4, y0 + 2), str(num_val), fill=(30, 64, 175), font=num_font)

            if show_answers:
                bbox = draw.textbbox((0, 0), ch, font=letter_font)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
                tx = x0 + (cell_size - tw) / 2
                ty = y0 + (cell_size - th) / 2 + 2
                draw.text((tx, ty), ch, fill=(15, 23, 42), font=letter_font)

    cur_y = grid_offset_y + grid_h + 24
    for text_line, is_hdr in clues_lines:
        if text_line:
            draw.text(
                (margin_x, cur_y),
                text_line,
                fill=(15, 23, 42) if is_hdr else (51, 65, 85),
                font=clue_bold_font if is_hdr else clue_font,
            )
        cur_y += line_height

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out_file), format="PNG")
    return str(out_file)


def render_crossword_pair(
    layout_data: dict[str, Any],
    output_dir: str | Path = "generated_crosswords",
    prefix: str = "crossword",
    title: str = "Krossvord",
) -> tuple[str, str]:
    """Bo'sh krossvord rasmi va javoblar kaliti rasmini alohida PNG fayllarga chizadi."""
    base_dir = Path(output_dir)
    blank_path = render_crossword_image(
        layout_data=layout_data,
        output_path=base_dir / f"{prefix}_blank.png",
        show_answers=False,
        title=title,
    )
    key_path = render_crossword_image(
        layout_data=layout_data,
        output_path=base_dir / f"{prefix}_key.png",
        show_answers=True,
        title=title,
    )
    return blank_path, key_path


def build_crossword_docx(
    layout_data: dict[str, Any],
    blank_image_path: str | Path,
    key_image_path: str | Path,
    output_path: str | Path = "krossvord.docx",
    title: str = "Krossvord",
) -> str:
    """Krossvord rasmlari (bo'sh va kalit) hamda Gorizontal/Vertikal savollarni .docx ga joylaydi."""
    doc = Document()
    for section in doc.sections:
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(title)
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(16)
    r_title.bold = True

    if Path(blank_image_path).exists():
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.add_run().add_picture(str(blank_image_path), width=Inches(5.8))

    savollar = layout_data.get("savollar") if isinstance(layout_data.get("savollar"), dict) else {}
    for direction_label in ("Gorizontal", "Vertikal"):
        entries = savollar.get(direction_label) if isinstance(savollar.get(direction_label), list) else []
        p_dh = doc.add_paragraph()
        p_dh.paragraph_format.space_before = Pt(8)
        r_dh = p_dh.add_run(direction_label)
        r_dh.font.name = "Times New Roman"
        r_dh.font.size = Pt(13)
        r_dh.bold = True

        for item in entries:
            p_item = doc.add_paragraph()
            p_item.paragraph_format.left_indent = Cm(0.6)
            p_item.paragraph_format.space_after = Pt(2)
            r_item = p_item.add_run(f"{item.get('raqam')}. {item.get('savol')}")
            r_item.font.name = "Times New Roman"
            r_item.font.size = Pt(12)

    doc.add_page_break()

    p_kh = doc.add_paragraph()
    p_kh.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_kh = p_kh.add_run(f"{title} — Javoblar kaliti")
    r_kh.font.name = "Times New Roman"
    r_kh.font.size = Pt(15)
    r_kh.bold = True

    if Path(key_image_path).exists():
        p_kimg = doc.add_paragraph()
        p_kimg.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_kimg.add_run().add_picture(str(key_image_path), width=Inches(5.8))

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return str(out_file)

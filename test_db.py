from __future__ import annotations

import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor


def _safe_filename(title: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "", (title or "hujjat").strip())
    cleaned = re.sub(r"\s+", "_", cleaned)[:50].strip("_")
    return cleaned or "hujjat"


def build_docx(data: dict[str, Any], out_dir: str | Path) -> str:
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    doc_type = str(data.get("doc_type") or "Hujjat").strip()
    title = str(data.get("title") or "Mavzu").strip()
    language = str(data.get("language") or "O'zbek").strip()
    style = str(data.get("style") or "Akademik").strip()
    page_target = int(data.get("page_count") or 10)
    plan: list[str] = [str(x).strip() for x in (data.get("plan") or []) if str(x).strip()]
    sections: list[dict[str, Any]] = list(data.get("sections") or [])
    references: list[str] = [str(x).strip() for x in (data.get("references") or []) if str(x).strip()]

    doc = Document()

    # Sahifa sozlamalari (standart maydonlar)
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(0.8)

    # Asosiy uslub: Times New Roman 14, 1.5 interval
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(14)
    normal_style.font.color.rgb = RGBColor(0x11, 0x18, 0x27)
    normal_style.paragraph_format.line_spacing = 1.5
    normal_style.paragraph_format.space_after = Pt(6)

    # 1. Sarlavha sahifa (Titul varaq)
    p_top = doc.add_paragraph()
    p_top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_top = p_top.add_run("O‘ZBEKISTON RESPUBLIKASI\nOLIY VA O‘RTA MAXSUS TA’LIM YO‘NALISHI BO‘YICHA\nAKADEMIK HUJJAT")
    r_top.font.name = "Times New Roman"
    r_top.font.size = Pt(12)
    r_top.bold = True

    doc.add_paragraph()
    doc.add_paragraph()

    p_kind = doc.add_paragraph()
    p_kind.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_kind = p_kind.add_run(doc_type.upper())
    r_kind.font.name = "Times New Roman"
    r_kind.font.size = Pt(18)
    r_kind.bold = True
    r_kind.font.color.rgb = RGBColor(0x0F, 0x29, 0x4A)

    doc.add_paragraph()

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(12)
    p_title.paragraph_format.space_after = Pt(18)
    r_title = p_title.add_run(f"«{title}»")
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(16)
    r_title.bold = True

    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_meta.paragraph_format.left_indent = Inches(2.2)
    r_meta = p_meta.add_run(
        f"Hujjat turi: {doc_type}\n"
        f"Til: {language}\n"
        f"Uslub: {style}\n"
        f"Mo‘ljallangan hajm: ~{page_target} bet"
    )
    r_meta.font.name = "Times New Roman"
    r_meta.font.size = Pt(14)

    doc.add_paragraph()
    doc.add_paragraph()
    doc.add_paragraph()

    p_year = doc.add_paragraph()
    p_year.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_year = p_year.add_run(f"{datetime.now().year}-yil")
    r_year.font.name = "Times New Roman"
    r_year.font.size = Pt(14)
    r_year.bold = True

    doc.add_page_break()

    # 2. Mundarija / Reja sahifasi
    p_toc_h = doc.add_paragraph()
    p_toc_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_toc_h = p_toc_h.add_run("MUNDARIJA / REJA")
    r_toc_h.font.name = "Times New Roman"
    r_toc_h.font.size = Pt(15)
    r_toc_h.bold = True

    if plan:
        for idx, item in enumerate(plan, start=1):
            p_item = doc.add_paragraph()
            p_item.paragraph_format.line_spacing = 1.5
            r_item = p_item.add_run(f"{idx}. {item}")
            r_item.font.name = "Times New Roman"
            r_item.font.size = Pt(14)
    else:
        for idx, sec in enumerate(sections, start=1):
            sec_heading = str(sec.get("heading") or f"{idx}-bo‘lim").strip()
            p_item = doc.add_paragraph()
            p_item.paragraph_format.line_spacing = 1.5
            r_item = p_item.add_run(f"{idx}. {sec_heading}")
            r_item.font.name = "Times New Roman"
            r_item.font.size = Pt(14)

    doc.add_page_break()

    # 3. Asosiy qism boblari
    for idx, sec in enumerate(sections, start=1):
        heading = str(sec.get("heading") or f"{idx}-bo‘lim").strip()
        body_text = str(sec.get("content") or "").strip()

        p_h = doc.add_paragraph()
        p_h.paragraph_format.space_before = Pt(10)
        p_h.paragraph_format.space_after = Pt(6)
        p_h.paragraph_format.keep_with_next = True
        r_h = p_h.add_run(heading)
        r_h.font.name = "Times New Roman"
        r_h.font.size = Pt(14)
        r_h.bold = True
        r_h.font.color.rgb = RGBColor(0x0F, 0x29, 0x4A)

        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body_text) if p.strip()]
        if not paragraphs and body_text:
            paragraphs = [line.strip() for line in body_text.splitlines() if line.strip()]

        for para in paragraphs:
            p_b = doc.add_paragraph()
            p_b.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p_b.paragraph_format.first_line_indent = Inches(0.45)
            p_b.paragraph_format.line_spacing = 1.5
            p_b.paragraph_format.space_after = Pt(6)
            r_b = p_b.add_run(para)
            r_b.font.name = "Times New Roman"
            r_b.font.size = Pt(14)

    # 4. Foydalanilgan adabiyotlar
    if references:
        p_ref_h = doc.add_paragraph()
        p_ref_h.paragraph_format.space_before = Pt(12)
        p_ref_h.paragraph_format.space_after = Pt(6)
        p_ref_h.paragraph_format.keep_with_next = True
        r_ref_h = p_ref_h.add_run("FOYDALANILGAN ADABIYOTLAR")
        r_ref_h.font.name = "Times New Roman"
        r_ref_h.font.size = Pt(14)
        r_ref_h.bold = True

        for i, ref in enumerate(references, start=1):
            p_ref = doc.add_paragraph()
            p_ref.paragraph_format.line_spacing = 1.5
            p_ref.paragraph_format.space_after = Pt(4)
            r_ref = p_ref.add_run(f"{i}. {ref}")
            r_ref.font.name = "Times New Roman"
            r_ref.font.size = Pt(14)

    file_name = f"{_safe_filename(title)}_{uuid.uuid4().hex[:8]}.docx"
    out_path = target_dir / file_name
    doc.save(str(out_path))
    return os.fspath(out_path)
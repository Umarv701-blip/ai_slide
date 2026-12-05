# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\documents\docx_builder.py
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt


def _set_cell_shading(cell: Any, fill_hex: str = "F1F5F9") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f"<w:shd {nsdecls('w')} w:fill=\"{fill_hex}\"/>")
    tc_pr.append(shd)


def _add_page_number_to_run(run: Any) -> None:
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")

    instr_text = OxmlElement("w:instrText")
    instr_text.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    instr_text.text = " PAGE "

    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")

    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")

    r_el = run._r
    r_el.append(fld_begin)
    r_el.append(instr_text)
    r_el.append(fld_sep)
    r_el.append(fld_end)


def _format_body_paragraph(p: Any, font_pt: float = 14.0, first_line_cm: float = 1.25, bold: bool = False) -> None:
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(6)
    if first_line_cm > 0:
        p.paragraph_format.first_line_indent = Cm(first_line_cm)
    for run in p.runs:
        run.font.name = "Times New Roman"
        run.font.size = Pt(font_pt)
        run.bold = bold or run.bold



import re as _re

def _clean_docx_str(val: Any) -> str:
    s = "" if val is None else str(val)
    # Yaroqsiz XML 1.0 boshqaruv belgilarini olib tashlash
    s = _re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]", "", s)
    return s

def build_referat_docx(
    data: dict[str, Any],
    output_path: str | Path = "referat.docx",
    shahar: str = "Toshkent",
    yil: int | None = None,
) -> str:
    """
    Referat JSON ma'lumotlaridan akademik talablarga mos .docx fayl yaratadi.
    - Times New Roman 14 pt
    - 1.5 qator oralig'i
    - Hoshiyalar: chap 3 sm, o'ng 1.5 sm, yuqori 2 sm, pastki 2 sm
    - Sahifa raqami pastda o'rtada
    - Abzas 1.25 sm
    - Titul varag'i va mundarija
    """
    doc = Document()

    year_val = yil or datetime.now().year
    city_val = (shahar or data.get("shahar") or "Toshkent").strip()
    inst_val = str(data.get("muassasa") or "Oliy ta'lim muassasasi").strip()
    topic_val = str(data.get("mavzu") or "Referat mavzusi").strip()
    author_val = str(data.get("muallif") or "Muallif").strip()
    level_val = str(data.get("daraja") or "bakalavr").strip()

    for section in doc.sections:
        section.left_margin = Cm(3.0)
        section.right_margin = Cm(1.5)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.different_first_page_header_footer = True

        footer = section.footer
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        frun = fp.add_run()
        frun.font.name = "Times New Roman"
        frun.font.size = Pt(12)
        _add_page_number_to_run(frun)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(14)

    # 1. TITUL VARAG'I
    p_inst = doc.add_paragraph()
    p_inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_inst.paragraph_format.line_spacing = 1.5
    r_inst = p_inst.add_run(_clean_docx_str(inst_val).upper())
    r_inst.font.name = "Times New Roman"
    r_inst.font.size = Pt(14)
    r_inst.bold = True

    doc.add_paragraph()
    doc.add_paragraph()

    p_label = doc.add_paragraph()
    p_label.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_label.paragraph_format.line_spacing = 1.5
    doc_kind = str((data.get("hujjat_nomi") or ("REFERAT" if str(data.get("daraja") or "").lower() != "" else "REFERAT"))).upper()
    if str(data.get("mavzu") or "").strip():
        doc_kind = "REFERAT" if "referat" in str(data.get("hujjat_turi") or "referat").lower() else doc_kind
    r_label = p_label.add_run(_clean_docx_str(doc_kind))
    r_label.font.name = "Times New Roman"
    r_label.font.size = Pt(18)
    r_label.bold = True

    doc.add_paragraph()

    p_topic = doc.add_paragraph()
    p_topic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_topic.paragraph_format.line_spacing = 1.5
    r_topic = p_topic.add_run(f"Mavzu: «{_clean_docx_str(topic_val)}»")
    r_topic.font.name = "Times New Roman"
    r_topic.font.size = Pt(16)
    r_topic.bold = True

    doc.add_paragraph()
    doc.add_paragraph()
    doc.add_paragraph()

    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_meta.paragraph_format.line_spacing = 1.5
    r_meta = p_meta.add_run(f"Bajardi: {_clean_docx_str(author_val)}\r\nBosqich: {_clean_docx_str(level_val)}")
    r_meta.font.name = "Times New Roman"
    r_meta.font.size = Pt(14)

    doc.add_paragraph()
    doc.add_paragraph()
    doc.add_paragraph()

    p_city = doc.add_paragraph()
    p_city.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_city.paragraph_format.line_spacing = 1.5
    r_city = p_city.add_run(f"{_clean_docx_str(city_val)} — {_clean_docx_str(year_val)}")
    r_city.font.name = "Times New Roman"
    r_city.font.size = Pt(14)

    doc.add_page_break()

    # 2. MUNDARIJA
    p_toc_title = doc.add_paragraph()
    p_toc_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_toc_title.paragraph_format.line_spacing = 1.5
    p_toc_title.paragraph_format.space_after = Pt(12)
    r_toc = p_toc_title.add_run("MUNDARIJA")
    r_toc.font.name = "Times New Roman"
    r_toc.font.size = Pt(14)
    r_toc.bold = True

    sections_data = data.get("bolimlar") if isinstance(data.get("bolimlar"), list) else []
    toc_entries: list[str] = [str(s.get("sarlavha") or "Bo'lim").strip() for s in sections_data if isinstance(s, dict)]
    toc_entries.append("Foydalanilgan adabiyotlar ro'yxati")

    for idx_toc, entry_title in enumerate(toc_entries, start=1):
        p_entry = doc.add_paragraph()
        p_entry.paragraph_format.line_spacing = 1.5
        p_entry.paragraph_format.space_after = Pt(4)
        p_entry.paragraph_format.first_line_indent = Cm(0)
        run_e = p_entry.add_run(f"{idx_toc}. {_clean_docx_str(entry_title)}")
        run_e.font.name = "Times New Roman"
        run_e.font.size = Pt(14)

    doc.add_page_break()

    # 3. ASOSIY BO'LIMLAR
    for sec in sections_data:
        if not isinstance(sec, dict):
            continue
        sec_title = str(sec.get("sarlavha") or "Bo'lim").strip()
        p_h = doc.add_paragraph()
        p_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_h.paragraph_format.line_spacing = 1.5
        p_h.paragraph_format.space_before = Pt(8)
        p_h.paragraph_format.space_after = Pt(10)
        p_h.paragraph_format.first_line_indent = Cm(0)
        r_h = p_h.add_run(_clean_docx_str(sec_title))
        r_h.font.name = "Times New Roman"
        r_h.font.size = Pt(14)
        r_h.bold = True

        paragraphs = sec.get("matn") if isinstance(sec.get("matn"), list) else []
        for para_text in paragraphs:
            cleaned_p = str(para_text or "").strip()
            if not _clean_docx_str(cleaned_p):
                continue
            p_body = doc.add_paragraph()
            p_body.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            r_b = p_body.add_run(_clean_docx_str(cleaned_p))
            r_b.font.name = "Times New Roman"
            r_b.font.size = Pt(14)
            _format_body_paragraph(p_body, font_pt=14.0, first_line_cm=1.25, bold=False)

    # 4. ADABIYOTLAR RO'YXATI
    p_ref_h = doc.add_paragraph()
    p_ref_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_ref_h.paragraph_format.line_spacing = 1.5
    p_ref_h.paragraph_format.space_before = Pt(10)
    p_ref_h.paragraph_format.space_after = Pt(10)
    p_ref_h.paragraph_format.first_line_indent = Cm(0)
    r_ref_h = p_ref_h.add_run("FOYDALANILGAN ADABIYOTLAR RO'YXATI")
    r_ref_h.font.name = "Times New Roman"
    r_ref_h.font.size = Pt(14)
    r_ref_h.bold = True

    refs = data.get("adabiyotlar") if isinstance(data.get("adabiyotlar"), list) else []
    for r_idx, ref_item in enumerate(refs, start=1):
        if not isinstance(ref_item, dict):
            continue
        ref_text = str(ref_item.get("matn") or "").strip()
        if not ref_text:
            continue
        need_check = bool(ref_item.get("tekshirish_kerak", False))
        suffix = " [TEKSHIRILSIN]" if need_check and "[TEKSHIRILSIN]" not in ref_text else ""
        p_ref = doc.add_paragraph()
        p_ref.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p_ref.paragraph_format.line_spacing = 1.5
        p_ref.paragraph_format.space_after = Pt(6)
        p_ref.paragraph_format.first_line_indent = Cm(1.25)
        r_item = p_ref.add_run(f"{r_idx}. {_clean_docx_str(ref_text)}{_clean_docx_str(suffix)}")
        r_item.font.name = "Times New Roman"
        r_item.font.size = Pt(14)

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return str(out_file)

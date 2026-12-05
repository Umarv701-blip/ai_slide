from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from google import genai
from google.genai import types

logger = logging.getLogger("ai_slide_bot.quiz_generator")

LETTERS: tuple[str, ...] = ("A", "B", "C", "D")
MODEL_NAME = os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite").strip() or "gemini-3.1-flash-lite"


class QuizGenerationError(Exception):
    """Test generatsiyasi xatoligi."""


def _clean_text(val: Any) -> str:
    s = "" if val is None else str(val)
    s = re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _truncate(text: str, max_len: int) -> str:
    text = _clean_text(text)
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def _extract_json_array(raw: str) -> list[dict[str, Any]]:
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise QuizGenerationError("Model javobidan JSON massiv topilmadi.")
    try:
        parsed = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise QuizGenerationError(f"JSON parse xatoligi: {exc.msg}") from exc
    if not isinstance(parsed, list):
        raise QuizGenerationError("Model javobi ro'yxat (list) ko'rinishida emas.")
    return [x for x in parsed if isinstance(x, dict)]


def _normalize_item(raw_item: dict[str, Any], default_diff: str) -> dict[str, Any] | None:
    savol = _clean_text(raw_item.get("savol") or raw_item.get("question"))
    if len(savol) < 8:
        return None

    opts_raw = raw_item.get("variantlar") or raw_item.get("options")
    if not isinstance(opts_raw, list) or len(opts_raw) < 4:
        return None

    options: list[str] = []
    for opt in opts_raw[:4]:
        o = _clean_text(opt)
        o = re.sub(r"^[A-Da-d][\)\.\:]\s*", "", o).strip()
        if not o:
            return None
        options.append(o)

    if len(set(o.lower() for o in options)) < 4:
        return None

    idx_val = raw_item.get("togri_javob_indeks", raw_item.get("correct_index", 0))
    if isinstance(idx_val, str) and idx_val.strip().upper() in LETTERS:
        correct_idx = LETTERS.index(idx_val.strip().upper())
    else:
        try:
            correct_idx = int(idx_val)
        except (TypeError, ValueError):
            correct_idx = 0
    if not 0 <= correct_idx <= 3:
        correct_idx = 0

    diff = _clean_text(raw_item.get("qiyinlik") or raw_item.get("difficulty") or default_diff).lower()
    if diff not in {"oson", "o'rta", "qiyin"}:
        diff = default_diff

    izoh = _clean_text(raw_item.get("izoh") or raw_item.get("explanation"))
    if not izoh:
        izoh = f"To'g'ri javob: {options[correct_idx]}."

    return {
        "savol": savol,
        "variantlar": options,
        "togri_javob_indeks": correct_idx,
        "qiyinlik": diff,
        "izoh": izoh,
    }


def shuffle_quiz_options(items: list[dict[str, Any]], seed: int | None = None) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    out: list[dict[str, Any]] = []
    for item in items:
        opts = list(item["variantlar"])
        correct_text = opts[item["togri_javob_indeks"]]
        rng.shuffle(opts)
        new_idx = opts.index(correct_text)
        copied = dict(item)
        copied["variantlar"] = opts
        copied["togri_javob_indeks"] = new_idx
        out.append(copied)
    return out


async def _generate_batch(
    client: genai.Client,
    topic: str,
    level: str,
    difficulty: str,
    batch_size: int,
    batch_no: int,
) -> list[dict[str, Any]]:
    prompt = (
        f"Mavzu: «{topic}» (Daraja: {level}).\n"
        f"Aynan {batch_size} ta '{difficulty}' darajadagi sifatli akademik test savoli tuzing (paket #{batch_no}).\n"
        "Qoidalar:\n"
        "1. Har bir savol o'zbek tilida, aniq va mantiqiy bo'lsin (savol <= 250 belgi).\n"
        "2. Har bir savolda 4 ta bir-biridan farqli javob varianti bo'lsin (har biri <= 85 belgi, A/B/C/D harflarisiz).\n"
        "3. Faqat JSON massiv qaytaring, boshqa matn yozmang:\n"
        '[{"savol": "...", "variantlar": ["...", "...", "...", "..."], "togri_javob_indeks": 0, '
        f'"qiyinlik": "{difficulty}", "izoh": "Qisqa ilmiy izoh (<= 160 belgi)"}}]'
    )

    last_err: Exception | None = None
    for attempt in range(2):
        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=MODEL_NAME,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.45 if attempt == 0 else 0.3,
                        response_mime_type="application/json",
                    ),
                ),
                timeout=35.0,
            )
            raw_text = (response.text or "").strip()
            if not raw_text:
                raise QuizGenerationError("Gemini bo'sh javob qaytardi.")
            raw_list = _extract_json_array(raw_text)
            normalized: list[dict[str, Any]] = []
            for row in raw_list:
                norm = _normalize_item(row, difficulty)
                if norm:
                    normalized.append(norm)
            if len(normalized) >= max(1, batch_size - 1):
                return normalized[:batch_size]
            raise QuizGenerationError(f"Yetarli valid savol qaytmadi ({len(normalized)}/{batch_size}).")
        except Exception as exc:
            last_err = exc
            logger.warning("Batch #%s (%s) urinish %s xatosi: %r", batch_no, difficulty, attempt + 1, exc)
            await asyncio.sleep(0.6)

    raise QuizGenerationError(f"{difficulty} savollar paketi xatosi: {type(last_err).__name__}: {last_err}")


async def generate_quiz(
    mavzu: str,
    daraja: str = "bakalavr",
    count: int = 20,
    tahlil_json: str = "{}",
) -> dict[str, Any]:
    cleaned_topic = _clean_text(mavzu)
    if not cleaned_topic:
        raise QuizGenerationError("Mavzu bo'sh bo'lishi mumkin emas.")

    api_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    if not api_key:
        raise QuizGenerationError(".env faylida GEMINI_API_KEY topilmadi.")

    client = genai.Client(api_key=api_key)

    # 20 ta savol: 5 oson + 7 o'rta + 8 qiyin (4 parallel so'rov)
    tasks = [
        _generate_batch(client, cleaned_topic, daraja, "oson", 5, 1),
        _generate_batch(client, cleaned_topic, daraja, "o'rta", 7, 2),
        _generate_batch(client, cleaned_topic, daraja, "qiyin", 4, 3),
        _generate_batch(client, cleaned_topic, daraja, "qiyin", 4, 4),
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    collected: list[dict[str, Any]] = []
    errors: list[str] = []
    for res in results:
        if isinstance(res, Exception):
            errors.append(str(res))
        else:
            collected.extend(res)

    # Takroriy savollarni tozalash
    unique_items: list[dict[str, Any]] = []
    seen_q: set[str] = set()
    for it in collected:
        key = it["savol"].lower()
        if key not in seen_q:
            seen_q.add(key)
            unique_items.append(it)

    # Agar 20 taga biroz yetmasa, qo'shimcha 1 paket bilan to'ldiramiz
    if len(unique_items) < count and len(unique_items) >= 10:
        missing = count - len(unique_items)
        try:
            extra = await _generate_batch(client, cleaned_topic, daraja, "o'rta", missing + 1, 5)
            for it in extra:
                key = it["savol"].lower()
                if key not in seen_q and len(unique_items) < count:
                    seen_q.add(key)
                    unique_items.append(it)
        except Exception as exc:
            logger.warning("Qo'shimcha savollar to'ldirishda ogohlantirish: %r", exc)

    if len(unique_items) < 5:
        detail = "; ".join(errors) if errors else "Noma'lum API xatosi"
        raise QuizGenerationError(detail)

    final_items = shuffle_quiz_options(unique_items[:count])
    return {
        "mavzu": cleaned_topic,
        "daraja": daraja,
        "testlar": final_items,
    }


def build_quiz_docx(quiz_data: dict[str, Any], output_path: str | Path = "test_savollari.docx") -> str:
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    topic = _clean_text(quiz_data.get("mavzu") or "Test")
    daraja = _clean_text(quiz_data.get("daraja") or "Bakalavr")
    items: list[dict[str, Any]] = quiz_data.get("testlar") or []

    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(1.5)

    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(14)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(f"«{topic.upper()}» MAVZUSI BO‘YICHA TEST SAVOLLARI")
    r_title.bold = True
    r_title.font.size = Pt(15)

    p_meta = doc.add_paragraph()
    p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_meta = p_meta.add_run(f"Daraja: {daraja.capitalize()} | Jami savollar soni: {len(items)} ta")
    r_meta.italic = True
    r_meta.font.size = Pt(12)

    doc.add_paragraph()

    for idx, item in enumerate(items, start=1):
        diff = _clean_text(item.get("qiyinlik") or "")
        badge = f" [{diff}]" if diff else ""
        p_q = doc.add_paragraph()
        p_q.paragraph_format.space_before = Pt(6)
        p_q.paragraph_format.space_after = Pt(2)
        r_q = p_q.add_run(f"{idx}. {_clean_text(item['savol'])}{badge}")
        r_q.bold = True

        for opt_idx, opt_text in enumerate(item["variantlar"]):
            letter = LETTERS[opt_idx] if opt_idx < len(LETTERS) else str(opt_idx + 1)
            p_o = doc.add_paragraph()
            p_o.paragraph_format.left_indent = Cm(0.75)
            p_o.paragraph_format.space_before = Pt(0)
            p_o.paragraph_format.space_after = Pt(1)
            p_o.add_run(f"{letter}) {_clean_text(opt_text)}")

    doc.add_page_break()
    p_key_h = doc.add_paragraph()
    p_key_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_kh = p_key_h.add_run("TO‘G‘RI JAVOBLAR KALITI VA IZOHLAR")
    r_kh.bold = True
    r_kh.font.size = Pt(15)

    doc.add_paragraph()

    for idx, item in enumerate(items, start=1):
        c_idx = int(item.get("togri_javob_indeks", 0))
        opts = item["variantlar"]
        letter = LETTERS[c_idx] if 0 <= c_idx < len(LETTERS) else "A"
        ans_text = _clean_text(opts[c_idx]) if 0 <= c_idx < len(opts) else ""
        izoh = _clean_text(item.get("izoh") or "")

        p_k = doc.add_paragraph()
        p_k.paragraph_format.space_before = Pt(3)
        p_k.paragraph_format.space_after = Pt(3)
        r_num = p_k.add_run(f"{idx}. {letter}) {ans_text}")
        r_num.bold = True
        r_num.font.size = Pt(12)
        if izoh:
            r_exp = p_k.add_run(f" — {izoh}")
            r_exp.font.size = Pt(12)

    doc.save(str(out_path))
    return str(out_path)

# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\doc_generator.py
from __future__ import annotations

import asyncio
import json
import os
import re
from collections.abc import Awaitable, Callable
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

load_dotenv()

AI_TIMEOUT_SECONDS = float(os.environ.get("AI_TIMEOUT_SECONDS") or "60")
AI_MAX_RETRIES = 2
GEMINI_MODEL = os.environ.get("GEMINI_MODEL") or "gemini-3.1-flash-lite"


class DocGenerationError(Exception):
    def __init__(self, user_message: str = "Hujjat yaratishda xatolik yuz berdi.", technical_detail: str = "") -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.technical_detail = technical_detail


class DocumentOutline(BaseModel):
    document_title: str = Field(..., min_length=2, max_length=250)
    plan: list[str] = Field(..., min_length=4, max_length=12)
    sections: list[str] = Field(..., min_length=4, max_length=10)
    references: list[str] = Field(default_factory=list, max_length=10)


class SectionContent(BaseModel):
    heading: str = Field(..., min_length=2, max_length=200)
    content: str = Field(..., min_length=80)


def _get_client() -> genai.Client:
    api_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    if not api_key:
        raise DocGenerationError(
            "AI API kaliti topilmadi. .env faylida GEMINI_API_KEY ni tekshiring.",
            "Missing GEMINI_API_KEY",
        )
    return genai.Client(api_key=api_key)


def _clean_json_text(raw: str) -> str:
    text = (raw or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


async def _call_gemini_with_retry(
    prompt: str,
    response_schema: type[BaseModel],
) -> dict[str, Any]:
    client = _get_client()
    last_exc: Exception | None = None

    for attempt in range(AI_MAX_RETRIES + 1):
        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    client.models.generate_content,
                    model=GEMINI_MODEL,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=response_schema,
                        temperature=0.6,
                    ),
                ),
                timeout=AI_TIMEOUT_SECONDS,
            )
            raw_text = getattr(response, "text", None) or ""
            cleaned = _clean_json_text(raw_text)
            parsed = json.loads(cleaned)
            validated = response_schema.model_validate(parsed)
            return validated.model_dump()
        except asyncio.TimeoutError as exc:
            last_exc = exc
            if attempt < AI_MAX_RETRIES:
                await asyncio.sleep(1.5 * (attempt + 1))
        except Exception as exc:
            last_exc = exc
            if attempt < AI_MAX_RETRIES:
                await asyncio.sleep(1.5 * (attempt + 1))

    raise DocGenerationError(
        "AI xizmatidan javob olishda vaqt tugadi yoki xato yuz berdi. Birozdan so'ng qayta urinib ko'ring.",
        repr(last_exc),
    )


def _target_chapters_count(doc_type: str, page_count: int) -> int:
    doc_lower = doc_type.lower()
    if "diplom" in doc_lower or "kurs" in doc_lower:
        return max(5, min(8, (page_count // 4) + 3))
    if "referat" in doc_lower or "mustaqil" in doc_lower:
        return max(4, min(6, (page_count // 3) + 2))
    return 4


async def generate_document_data(
    *,
    doc_type: str,
    topic: str,
    page_count: int,
    language: str = "O'zbek",
    style: str = "Akademik",
    on_progress: Callable[[str], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    chapter_count = _target_chapters_count(doc_type, page_count)
    words_per_section = max(220, int((page_count * 260) / max(1, chapter_count)))

    if on_progress:
        await on_progress("Reja va bo'limlar tuzilmoqda...")

    outline_prompt = (
        f"Sen tajribali ilmiy-uslubiy muharrirsan.\n"
        f"Hujjat turi: {doc_type}\n"
        f"Mavzu: {topic}\n"
        f"Til: {language}\n"
        f"Uslub: {style}\n"
        f"Taxminiy hajm: {page_count} bet.\n\n"
        f"Vazifa:\n"
        f"1. Hujjat uchun aniq sarlavha (document_title) yoz.\n"
        f"2. Mundarija/reja (plan) ro'yxatini tuz (Kirish, {chapter_count} ta asosiy bo'lim, Xulosa, Adabiyotlar).\n"
        f"3. Aynan {chapter_count} ta yoziladigan bo'lim sarlavhasini (sections) ber (masalan: '1. Kirish', '2. ...', 'Xulosa').\n"
        f"4. {language} tilida 4-6 ta ilmiy/amaliy adabiyot (references) keltir.\n"
        f"Faqat {language} tilida va {style} uslubda javob ber."
    )

    outline = await _call_gemini_with_retry(outline_prompt, DocumentOutline)
    section_titles: list[str] = [str(s).strip() for s in outline["sections"] if str(s).strip()][:chapter_count]
    if not section_titles:
        section_titles = ["1. Kirish", "2. Asosiy qism", "3. Xulosa"]

    built_sections: list[dict[str, Any]] = []
    total_steps = len(section_titles)

    for idx, heading in enumerate(section_titles, start=1):
        if on_progress:
            await on_progress(f"Bo'lim yozilmoqda ({idx}/{total_steps}): {heading}")

        sec_prompt = (
            f"Sen '{doc_type}' hujjatini yozayotgan mutaxassissan.\n"
            f"Umumiy mavzu: {topic}\n"
            f"Hujjat sarlavhasi: {outline['document_title']}\n"
            f"Hozirgi bo'lim: {heading}\n"
            f"Til: {language}\n"
            f"Uslub: {style}\n"
            f"Maqsadli hajm: taxminan {words_per_section} so'z.\n\n"
            f"Bo'lim matnini izchil, mazmunli va mantiqiy abzatslarga bo'lib yoz. "
            f"Markdown belgilarisiz (**, ##, ``` ishlatmasdan), toza matn ko'rinishida yoz."
        )

        sec_res = await _call_gemini_with_retry(sec_prompt, SectionContent)
        clean_content = re.sub(r"[#*_`]+", "", str(sec_res["content"])).strip()
        built_sections.append(
            {
                "heading": str(sec_res["heading"]).strip() or heading,
                "content": clean_content,
            }
        )

    return {
        "doc_type": doc_type,
        "title": outline["document_title"],
        "language": language,
        "style": style,
        "page_count": page_count,
        "plan": outline["plan"],
        "sections": built_sections,
        "references": outline.get("references") or [],
    }


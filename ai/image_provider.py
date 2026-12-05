from __future__ import annotations

import asyncio
import base64
import logging
import os
from typing import Any

from dotenv import load_dotenv

from ai.analyzer import _get_api_key

load_dotenv()

logger = logging.getLogger("ai_slide_bot.image_provider")

ALLOWED_ASPECTS: tuple[str, ...] = ("16:9", "1:1", "9:16")


class ImageProviderError(Exception):
    """Rasm yaratish provayderida yuzaga kelgan xatolik (kredit qaytarilishi kerak)."""


class ImageSafetyBlockedError(ImageProviderError):
    """Rasm xavfsizlik filtri tomonidan bloklangan holat."""


def _normalize_aspect(aspect: str) -> str:
    raw = (aspect or "").strip()
    return raw if raw in ALLOWED_ASPECTS else "16:9"


def _get_image_model_name() -> str:
    return (
        os.environ.get("GEMINI_IMAGE_MODEL")
        or os.environ.get("IMAGEN_MODEL")
        or "imagen-3.0-generate-002"
    ).strip()


def _extract_bytes_from_google_response(response: Any) -> bytes:
    # 1. Imagen generate_images javobi: generated_images[].image.image_bytes
    gen_images = getattr(response, "generated_images", None)
    if isinstance(gen_images, list) and gen_images:
        for item in gen_images:
            img_obj = getattr(item, "image", None)
            raw_bytes = getattr(img_obj, "image_bytes", None)
            if isinstance(raw_bytes, (bytes, bytearray)) and len(raw_bytes) > 0:
                return bytes(raw_bytes)

    # 2. Gemini inline_data javobi: candidates[].content.parts[].inline_data.data
    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        finish_reason = str(getattr(cand, "finish_reason", "") or "").upper()
        if "SAFETY" in finish_reason or "BLOCK" in finish_reason:
            raise ImageSafetyBlockedError(
                "Rasm xavfsizlik filtri sababli yaratilmadi. Prompt matnini o'zgartirib qayta urinib ko'ring."
            )
        content = getattr(cand, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            inline = getattr(part, "inline_data", None)
            data_val = getattr(inline, "data", None)
            if isinstance(data_val, (bytes, bytearray)) and len(data_val) > 0:
                return bytes(data_val)
            if isinstance(data_val, str) and data_val.strip():
                try:
                    decoded = base64.b64decode(data_val, validate=False)
                    if decoded:
                        return decoded
                except Exception:
                    pass

    raise ImageProviderError("Provayder rasm baytlarini qaytarmadi.")


def _generate_google_image_sync(prompt: str, negative: str, aspect: str) -> bytes:
    api_key = _get_api_key()
    if not api_key:
        raise ImageProviderError("GEMINI_API_KEY topilmadi.")

    model_name = _get_image_model_name()
    aspect_ratio = _normalize_aspect(aspect)
    full_prompt = prompt.strip()
    if negative and negative.strip():
        full_prompt = f"{full_prompt}. Avoid: {negative.strip()}"

    try:
        from google import genai
        from google.genai import types
        from google.genai import errors as genai_errors
    except Exception as exc:
        raise ImageProviderError(f"google-genai kutubxonasi yuklanmadi: {exc}") from exc

    client = genai.Client(api_key=api_key)

    try:
        if "imagen" in model_name.lower():
            resp = client.models.generate_images(
                model=model_name,
                prompt=full_prompt,
                config=types.GenerateImagesConfig(
                    number_of_images=1,
                    aspect_ratio=aspect_ratio,
                    output_mime_type="image/png",
                ),
            )
            return _extract_bytes_from_google_response(resp)

        resp = client.models.generate_content(
            model=model_name,
            contents=full_prompt,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
            ),
        )
        return _extract_bytes_from_google_response(resp)
    except ImageSafetyBlockedError:
        raise
    except Exception as exc:
        msg = str(exc)
        low = msg.lower()
        if any(k in low for k in ("safety", "blocked", "prohibited", "policy", "harm")):
            raise ImageSafetyBlockedError(
                "Xavfsizlik filtri rasm yaratishni blokladi. Promptni o'zgartirib ko'ring."
            ) from exc
        if isinstance(exc, getattr(genai_errors, "APIError", Exception)):
            raise ImageProviderError(f"Rasm provayderi API xatosi: {msg}") from exc
        raise ImageProviderError(f"Rasm yaratishda xatolik: {msg}") from exc


async def generate_image(prompt: str, negative: str = "", aspect: str = "16:9") -> bytes:
    """
    Berilgan inglizcha prompt, negative prompt va nisbat ('16:9' | '1:1' | '9:16')
    asosida rasm baytlarini (PNG/JPEG bytes) qaytaradi.
    Boshqa provayderga o'tish uchun faqat shu fayl ichidagi logikani o'zgartiring.
    """
    cleaned_prompt = " ".join((prompt or "").strip().split())
    if len(cleaned_prompt) < 3:
        raise ImageProviderError("Rasm prompti bo'sh yoki juda qisqa.")

    timeout_sec = float(os.environ.get("IMAGE_TIMEOUT_SECONDS") or "120")
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(_generate_google_image_sync, cleaned_prompt, negative, aspect),
            timeout=timeout_sec,
        )
    except ImageProviderError:
        raise
    except asyncio.TimeoutError as exc:
        raise ImageProviderError("Rasm yaratish vaqti tugadi. Qayta urinib ko'ring.") from exc
    except Exception as exc:
        raise ImageProviderError(f"Kutilmagan rasm xatosi: {exc}") from exc

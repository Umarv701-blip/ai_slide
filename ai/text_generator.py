# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\text_generator.py
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any

from dotenv import load_dotenv

from ai.analyzer import _get_api_key, _get_gemini_model_name, _normalize_daraja
from ai.conceptor import ConceptError, generate_concept
from ai.prompts.base import BASE_RULES
from ai.prompts.presentation_text import TEXT_GEN_SYSTEM_EXTRA, TEXT_GEN_USER_TEMPLATE
from database import get_recent_analysis

load_dotenv()

logger = logging.getLogger("ai_slide_bot.text_generator")

REQUIRED_TEXT_KEYS: tuple[str, ...] = (
    "taqdimot_sarlavhasi",
    "slaydlar",
    "xulosa_tezislari",
)


class TextGenerationError(Exception):
    """Taqdimot yoki akademik matn generatsiyasida yuzaga keladigan xatolik."""


def _build_text_system_prompt(daraja: str) -> str:
    base_rendered = BASE_RULES.replace("{daraja}", daraja)
    return f"{base_rendered}\n\n{TEXT_GEN_SYSTEM_EXTRA}"


def _build_text_user_prompt(
    daraja: str,
    konsepsiya_json: dict[str, Any],
    tahlil_json: dict[str, Any],
    extra_hint: str = "",
) -> str:
    concept_str = json.dumps(konsepsiya_json, ensure_ascii=False, indent=2)
    analysis_str = json.dumps(tahlil_json, ensure_ascii=False, indent=2)
    prompt = (
        TEXT_GEN_USER_TEMPLATE.replace("{daraja}", daraja)
        .replace("{konsepsiya_json}", concept_str)
        .replace("{tahlil_json}", analysis_str)
    )
    if extra_hint:
        prompt = f"{prompt}\n\nQo'shimcha talab: {extra_hint}"
    return prompt


def _extract_json_text(raw_text: str) -> str:
    cleaned = (raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1].strip()
    return cleaned.strip()


def _call_genai_text_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_budget=0), 
            system_instruction=system_prompt,
            response_mime_type="application/json",
            temperature=0.45,
        ),
    )
    return getattr(response, "text", None) or ""


def _call_legacy_text_sync(system_prompt: str, user_prompt: str, model_name: str, api_key: str) -> str:
    import google.generativeai as genai_legacy

    genai_legacy.configure(api_key=api_key)
    model = genai_legacy.GenerativeModel(
        model_name=model_name,
        system_instruction=system_prompt,
        generation_config={
            "response_mime_type": "application/json",
            "temperature": 0.45,
        },
    )
    response = model.generate_content(user_prompt)
    return getattr(response, "text", None) or ""


async def _request_text_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise TextGenerationError("AI API kaliti topilmadi. .env faylida GEMINI_API_KEY ni kiriting.")

    model_name = _get_gemini_model_name()
    timeout_sec = float(os.environ.get("AI_TIMEOUT_SECONDS") or "90")

    try:
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_call_genai_text_sync, system_prompt, user_prompt, model_name, api_key),
            timeout=timeout_sec,
        )
    except ModuleNotFoundError:
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_call_legacy_text_sync, system_prompt, user_prompt, model_name, api_key),
            timeout=timeout_sec,
        )

    parsed = json.loads(_extract_json_text(raw_text))
    if not isinstance(parsed, dict):
        raise json.JSONDecodeError("Javob JSON obyekt (dict) emas.", raw_text, 0)
    return parsed


def _validate_text_payload(data: dict[str, Any]) -> tuple[bool, str]:
    missing = [k for k in REQUIRED_TEXT_KEYS if k not in data]
    if missing:
        return False, f"Yetishmayotgan kalitlar: {', '.join(missing)}"

    slides = data.get("slaydlar")
    if not isinstance(slides, list) or len(slides) < 3:
        return False, "'slaydlar' ro'yxatida kamida 3 ta slayd bo'lishi kerak."

    return True, ""


async def generate_presentation_text(
    mavzu: str,
    daraja: str = "bakalavr",
    vazifa: str = "taqdimot",
    user_id: int | None = None,
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """
    Keshlangan yoki yangi yaratilgan tahlil va konsepsiya JSON asosida taqdimot matnini generatsiya qiladi.
    """
    cleaned_topic = " ".join((mavzu or "").strip().split())
    if len(cleaned_topic) < 2:
        raise ValueError("Mavzu matni juda qisqa yoki bo'sh.")

    normalized_level = _normalize_daraja(daraja)

    cached = None
    if use_cache:
        cached = await get_recent_analysis(
            mavzu=cleaned_topic,
            daraja=normalized_level,
            user_id=user_id,
            max_age_hours=24,
        )

    analysis_data = tahlil_json
    if analysis_data is None and cached and isinstance(cached.get("tahlil"), dict):
        analysis_data = cached["tahlil"]

    concept_data = konsepsiya_json
    if concept_data is None and cached and isinstance(cached.get("konsepsiya"), dict):
        concept_data = cached["konsepsiya"]

    if concept_data is None:
        try:
            concept_data = await generate_concept(
                mavzu=cleaned_topic,
                vazifa=vazifa,
                daraja=normalized_level,
                user_id=user_id,
                tahlil_json=analysis_data,
                use_cache=use_cache,
            )
        except ConceptError as exc:
            raise TextGenerationError(str(exc)) from exc

    if analysis_data is None and use_cache:
        refreshed = await get_recent_analysis(
            mavzu=cleaned_topic,
            daraja=normalized_level,
            user_id=user_id,
            max_age_hours=24,
        )
        if refreshed and isinstance(refreshed.get("tahlil"), dict):
            analysis_data = refreshed["tahlil"]

    if analysis_data is None:
        raise TextGenerationError("Tahlil ma'lumotlari topilmadi.")

    system_prompt = _build_text_system_prompt(normalized_level)
    user_prompt = _build_text_user_prompt(normalized_level, concept_data, analysis_data)

    data: dict[str, Any] | None = None
    for attempt in range(2):
        try:
            prompt_to_send = (
                user_prompt
                if attempt == 0
                else _build_text_user_prompt(
                    normalized_level,
                    concept_data,
                    analysis_data,
                    extra_hint="Faqat bitta to'g'ri JSON obyekt qaytaring va barcha majburiy kalitlarni kiriting.",
                )
            )
            data = await _request_text_json(system_prompt, prompt_to_send)
            break
        except json.JSONDecodeError as exc:
            if attempt == 1:
                raise TextGenerationError("Taqdimot matni JSON formatida qaytmadi.") from exc

    assert data is not None
    is_ok, reason = _validate_text_payload(data)
    if not is_ok:
        raise TextGenerationError(f"Taqdimot matni tuzilmasi to'liq emas: {reason}")

    return data


from ai.prompts.slides import SLIDES_SYSTEM_EXTRA, SLIDES_USER_TEMPLATE

ALLOWED_SLIDE_TYPES: tuple[str, ...] = (
    "muqova",
    "reja",
    "kontent",
    "statistika",
    "jadval",
    "timeline",
    "xulosa",
)

ALLOWED_VISUAL_FORMATS: tuple[str, ...] = (
    "rasm",
    "diagramma",
    "grafik",
    "jadval",
    "timeline",
    "statistik_karta",
    "ikonka",
    "infografika",
)

ALLOWED_LAYOUTS: tuple[str, ...] = (
    "matn_chapda_rasm_ongda",
    "matn_ongda_rasm_chapda",
    "markazda_katta_raqam",
    "ikki_ustun",
    "toliq_kenglikdagi_vizual",
)


def _limit_words(text: str, max_words: int) -> str:
    words = (text or "").strip().split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]).rstrip(",;:-") + "..."


def _build_slides_system_prompt(daraja: str) -> str:
    base_rendered = BASE_RULES.replace("{daraja}", daraja)
    return f"{base_rendered}\n\n{SLIDES_SYSTEM_EXTRA}"


def _build_slides_user_prompt(
    mavzu: str,
    muallif: str,
    muassasa: str,
    slayd_soni: int,
    tahlil_json: dict[str, Any],
    konsepsiya_json: dict[str, Any],
    tur: str,
    extra_hint: str = "",
) -> str:
    prompt = (
        SLIDES_USER_TEMPLATE.replace("{mavzu}", mavzu)
        .replace("{muallif}", muallif)
        .replace("{muassasa}", muassasa)
        .replace("{slayd_soni}", str(slayd_soni))
        .replace("{tahlil_json}", json.dumps(tahlil_json, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(konsepsiya_json, ensure_ascii=False, indent=2))
    )
    mode_note = (
        "Taqdimot turi: 'professional'. 'vizual.format' == 'rasm' bo'lgan slaydlar uchun 'rasm_prompt_en' ni "
        "ingliz tilida, matnsiz/yozuvsiz ko'rinishda aniq yozing."
        if tur == "professional"
        else "Taqdimot turi: 'oddiy'. Rasm yaratilmaydi; 'vizual.format' ni 'diagramma', 'grafik', "
        "'jadval', 'timeline', 'statistik_karta', 'ikonka' yoki 'infografika' qiling va 'rasm_prompt_en' ni bo'sh qoldiring."
    )
    prompt = f"{prompt}\n\n{mode_note}"
    if extra_hint:
        prompt = f"{prompt}\n\nQo'shimcha talab: {extra_hint}"
    return prompt


def _normalize_single_slide(
    raw: dict[str, Any],
    index: int,
    total: int,
    mavzu: str,
    muallif: str,
    muassasa: str,
    tur_mode: str,
) -> dict[str, Any]:
    raw_type = str(raw.get("tur") or "").strip().lower()
    if index == 1:
        slide_type = "muqova"
    elif index == 2:
        slide_type = "reja"
    elif index == total:
        slide_type = "xulosa"
    else:
        slide_type = raw_type if raw_type in ALLOWED_SLIDE_TYPES and raw_type not in ("muqova", "reja", "xulosa") else "kontent"

    raw_title = str(raw.get("sarlavha") or "").strip()
    if index == 1 and not raw_title:
        raw_title = mavzu
    elif not raw_title:
        raw_title = f"{mavzu} - {index}-qism"
    sarlavha = _limit_words(raw_title, 8)

    raw_bullets = raw.get("tezislar")
    if not isinstance(raw_bullets, list):
        raw_bullets = []
    tezislar: list[str] = []
    for item in raw_bullets[:5]:
        cleaned = _limit_words(str(item or "").strip(), 12)
        if cleaned:
            tezislar.append(cleaned)

    if index == 1:
        meta_line = _limit_words(f"Muallif: {muallif} | Muassasa: {muassasa}", 12)
        if meta_line not in tezislar:
            tezislar.insert(0, meta_line)
        tezislar = tezislar[:3]

    if not tezislar:
        tezislar = [_limit_words(f"{sarlavha} bo'yicha asosiy yo'nalish", 12)]

    spiker_izohi = str(raw.get("spiker_izohi") or "").strip()
    if not spiker_izohi:
        spiker_izohi = (
            f"Ushbu slaydda {sarlavha.lower()} masalasini ko'rib chiqamiz. "
            f"Asosiy e'tiborni amaliy ahamiyat va mavzu mantig'iga qaratamiz."
        )

    raw_viz = raw.get("vizual") if isinstance(raw.get("vizual"), dict) else {}
    v_fmt = str(raw_viz.get("format") or "").strip().lower()
    if tur_mode == "oddiy" and v_fmt == "rasm":
        v_fmt = "infografika"
    if v_fmt not in ALLOWED_VISUAL_FORMATS:
        v_fmt = "infografika" if tur_mode == "oddiy" else "rasm"

    v_desc = str(raw_viz.get("tavsif") or f"{sarlavha} uchun ko'rgazmali ko'rsatma").strip()
    v_prompt_en = ""
    if tur_mode == "professional" and v_fmt == "rasm":
        v_prompt_en = str(raw_viz.get("rasm_prompt_en") or "").strip()
        if not v_prompt_en:
            v_prompt_en = (
                f"Clean academic presentation visual illustrating {v_desc}, "
                f"modern editorial style, no text, no watermark"
            )

    layout = str(raw.get("joylashuv") or "").strip()
    if layout not in ALLOWED_LAYOUTS:
        if slide_type == "statistika":
            layout = "markazda_katta_raqam"
        elif slide_type in ("jadval", "timeline"):
            layout = "toliq_kenglikdagi_vizual"
        elif v_fmt == "rasm":
            layout = "matn_chapda_rasm_ongda" if index % 2 == 1 else "matn_ongda_rasm_chapda"
        else:
            layout = "ikki_ustun"

    return {
        "nomer": index,
        "tur": slide_type,
        "sarlavha": sarlavha,
        "tezislar": tezislar,
        "spiker_izohi": spiker_izohi,
        "vizual": {
            "format": v_fmt,
            "tavsif": v_desc,
            "rasm_prompt_en": v_prompt_en,
        },
        "joylashuv": layout,
    }


def _balance_slides_count(raw_slides: list[Any], target_count: int) -> list[dict[str, Any]]:
    valid_raw = [item for item in raw_slides if isinstance(item, dict)]
    if not valid_raw:
        valid_raw = [{"tur": "kontent", "sarlavha": "Asosiy mazmun", "tezislar": ["Asosiy tezis"]}]

    if len(valid_raw) > target_count:
        cover = valid_raw[0]
        ending = valid_raw[-1]
        middle = valid_raw[1:-1]
        needed_middle = max(0, target_count - 2)
        trimmed = [cover] + middle[:needed_middle] + ([ending] if target_count > 1 else [])
        return trimmed[:target_count]

    if len(valid_raw) < target_count:
        cover = valid_raw[0]
        ending = valid_raw[-1] if len(valid_raw) > 1 else {"tur": "xulosa", "sarlavha": "Xulosa", "tezislar": ["Asosiy xulosa"]}
        middle = valid_raw[1:-1] if len(valid_raw) > 2 else valid_raw[:1]
        expanded = list(middle)
        idx = 0
        while len(expanded) < max(0, target_count - 2):
            src = middle[idx % len(middle)]
            clone = json.loads(json.dumps(src, ensure_ascii=False))
            clone["sarlavha"] = _limit_words(f"{clone.get('sarlavha', 'Davomi')} (tahlil davomi)", 8)
            expanded.append(clone)
            idx += 1
        return ([cover] + expanded + [ending])[:target_count]

    return valid_raw


async def generate_slides(
    mavzu: str,
    muallif: str = "",
    muassasa: str = "",
    slayd_soni: int = 10,
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    tur: str = "professional",
    daraja: str = "bakalavr",
    user_id: int | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """
    12-15 ta slayddan iborat taqdimot matni, spiker izohi va vizual ko'rsatmalarini qaytaradi.
    """
    cleaned_topic = " ".join((mavzu or "").strip().split())
    if len(cleaned_topic) < 2:
        raise ValueError("Mavzu matni juda qisqa yoki bo'sh.")

    try:
        target_slides = int(slayd_soni)
    except (TypeError, ValueError) as exc:
        raise ValueError("slayd_soni 12 dan 15 gacha butun son bo'lishi kerak.") from exc

    if not (12 <= target_slides <= 15):
        raise ValueError("slayd_soni faqat 12–15 oralig'ida bo'lishi kerak.")

    if not isinstance(tahlil_json, dict) or not tahlil_json:
        raise ValueError("tahlil_json bo'sh bo'lmagan dict bo'lishi kerak.")
    if not isinstance(konsepsiya_json, dict) or not konsepsiya_json:
        raise ValueError("konsepsiya_json bo'sh bo'lmagan dict bo'lishi kerak.")

    mode = (tur or "professional").strip().lower()
    if mode not in ("oddiy", "professional"):
        mode = "professional"

    normalized_level = _normalize_daraja(daraja)
    author_clean = (muallif or "Muallif ko'rsatilmagan").strip()
    inst_clean = (muassasa or "Muassasa ko'rsatilmagan").strip()

    system_prompt = _build_slides_system_prompt(normalized_level)
    user_prompt = _build_slides_user_prompt(
        mavzu=cleaned_topic,
        muallif=author_clean,
        muassasa=inst_clean,
        slayd_soni=target_slides,
        tahlil_json=tahlil_json,
        konsepsiya_json=konsepsiya_json,
        tur=mode,
    )

    parsed: dict[str, Any] | None = None
    for attempt in range(2):
        try:
            prompt_to_send = (
                user_prompt
                if attempt == 0
                else _build_slides_user_prompt(
                    mavzu=cleaned_topic,
                    muallif=author_clean,
                    muassasa=inst_clean,
                    slayd_soni=target_slides,
                    tahlil_json=tahlil_json,
                    konsepsiya_json=konsepsiya_json,
                    tur=mode,
                    extra_hint=f"Aynan {target_slides} ta slayddan iborat to'g'ri JSON qaytaring.",
                )
            )
            parsed = await _request_text_json(system_prompt, prompt_to_send)
            break
        except json.JSONDecodeError as exc:
            if attempt == 1:
                raise TextGenerationError("Slaydlar JSON formatida qaytmadi.") from exc

    assert parsed is not None
    raw_slides = parsed.get("slaydlar")
    if not isinstance(raw_slides, list) or not raw_slides:
        raise TextGenerationError("'slaydlar' ro'yxati bo'sh yoki noto'g'ri.")

    if len(raw_slides) != target_slides:
        retry_prompt = _build_slides_user_prompt(
            mavzu=cleaned_topic,
            muallif=author_clean,
            muassasa=inst_clean,
            slayd_soni=target_slides,
            tahlil_json=tahlil_json,
            konsepsiya_json=konsepsiya_json,
            tur=mode,
            extra_hint=(
                f"Oldingi javobda {len(raw_slides)} ta slayd chiqdi. "
                f"Aynan {target_slides} ta slayd qaytaring; yetishmasa xulosa oldidan bo'lim qo'shing, ortiqchasini qisqartiring."
            ),
        )
        try:
            retry_parsed = await _request_text_json(system_prompt, retry_prompt)
            if isinstance(retry_parsed.get("slaydlar"), list) and retry_parsed["slaydlar"]:
                raw_slides = retry_parsed["slaydlar"]
        except json.JSONDecodeError:
            pass

    balanced_raw = _balance_slides_count(raw_slides, target_slides)
    normalized_slides = [
        _normalize_single_slide(
            raw=item,
            index=idx + 1,
            total=target_slides,
            mavzu=cleaned_topic,
            muallif=author_clean,
            muassasa=inst_clean,
            tur_mode=mode,
        )
        for idx, item in enumerate(balanced_raw)
    ]

    return {
        "mavzu": cleaned_topic,
        "muallif": author_clean,
        "muassasa": inst_clean,
        "slayd_soni": target_slides,
        "tur": mode,
        "slaydlar": normalized_slides,
    }


from ai.prompts.slides import SLIDES_SYSTEM_EXTRA, SLIDES_USER_TEMPLATE

ALLOWED_SLIDE_TYPES: tuple[str, ...] = (
    "muqova",
    "reja",
    "kontent",
    "statistika",
    "jadval",
    "timeline",
    "xulosa",
)

ALLOWED_VISUAL_FORMATS: tuple[str, ...] = (
    "rasm",
    "diagramma",
    "grafik",
    "jadval",
    "timeline",
    "statistik_karta",
    "ikonka",
    "infografika",
)

ALLOWED_LAYOUTS: tuple[str, ...] = (
    "matn_chapda_rasm_ongda",
    "matn_ongda_rasm_chapda",
    "markazda_katta_raqam",
    "ikki_ustun",
    "toliq_kenglikdagi_vizual",
)


def _limit_words(text: str, max_words: int) -> str:
    words = (text or "").strip().split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]).rstrip(",;:-") + "..."


def _build_slides_system_prompt(daraja: str) -> str:
    base_rendered = BASE_RULES.replace("{daraja}", daraja)
    return f"{base_rendered}\n\n{SLIDES_SYSTEM_EXTRA}"


def _build_slides_user_prompt(
    mavzu: str,
    muallif: str,
    muassasa: str,
    slayd_soni: int,
    tahlil_json: dict[str, Any],
    konsepsiya_json: dict[str, Any],
    tur: str,
    extra_hint: str = "",
) -> str:
    prompt = (
        SLIDES_USER_TEMPLATE.replace("{mavzu}", mavzu)
        .replace("{muallif}", muallif)
        .replace("{muassasa}", muassasa)
        .replace("{slayd_soni}", str(slayd_soni))
        .replace("{tahlil_json}", json.dumps(tahlil_json, ensure_ascii=False, indent=2))
        .replace("{konsepsiya_json}", json.dumps(konsepsiya_json, ensure_ascii=False, indent=2))
    )
    mode_note = (
        "Taqdimot turi: 'professional'. 'vizual.format' == 'rasm' bo'lgan slaydlar uchun 'rasm_prompt_en' ni "
        "ingliz tilida, matnsiz/yozuvsiz ko'rinishda aniq yozing."
        if tur == "professional"
        else "Taqdimot turi: 'oddiy'. Rasm yaratilmaydi; 'vizual.format' ni 'diagramma', 'grafik', "
        "'jadval', 'timeline', 'statistik_karta', 'ikonka' yoki 'infografika' qiling va 'rasm_prompt_en' ni bo'sh qoldiring."
    )
    prompt = f"{prompt}\n\n{mode_note}"
    if extra_hint:
        prompt = f"{prompt}\n\nQo'shimcha talab: {extra_hint}"
    return prompt


def _normalize_single_slide(
    raw: dict[str, Any],
    index: int,
    total: int,
    mavzu: str,
    muallif: str,
    muassasa: str,
    tur_mode: str,
) -> dict[str, Any]:
    raw_type = str(raw.get("tur") or "").strip().lower()
    if index == 1:
        slide_type = "muqova"
    elif index == 2:
        slide_type = "reja"
    elif index == total:
        slide_type = "xulosa"
    else:
        slide_type = raw_type if raw_type in ALLOWED_SLIDE_TYPES and raw_type not in ("muqova", "reja", "xulosa") else "kontent"

    raw_title = str(raw.get("sarlavha") or "").strip()
    if index == 1 and not raw_title:
        raw_title = mavzu
    elif not raw_title:
        raw_title = f"{mavzu} - {index}-qism"
    sarlavha = _limit_words(raw_title, 8)

    raw_bullets = raw.get("tezislar")
    if not isinstance(raw_bullets, list):
        raw_bullets = []
    tezislar: list[str] = []
    for item in raw_bullets[:5]:
        cleaned = _limit_words(str(item or "").strip(), 12)
        if cleaned:
            tezislar.append(cleaned)

    if index == 1:
        meta_line = _limit_words(f"Muallif: {muallif} | Muassasa: {muassasa}", 12)
        if meta_line not in tezislar:
            tezislar.insert(0, meta_line)
        tezislar = tezislar[:3]

    if not tezislar:
        tezislar = [_limit_words(f"{sarlavha} bo'yicha asosiy yo'nalish", 12)]

    spiker_izohi = str(raw.get("spiker_izohi") or "").strip()
    if not spiker_izohi:
        spiker_izohi = (
            f"Ushbu slaydda {sarlavha.lower()} masalasini ko'rib chiqamiz. "
            f"Asosiy e'tiborni amaliy ahamiyat va mavzu mantig'iga qaratamiz."
        )

    raw_viz = raw.get("vizual") if isinstance(raw.get("vizual"), dict) else {}
    v_fmt = str(raw_viz.get("format") or "").strip().lower()
    if tur_mode == "oddiy" and v_fmt == "rasm":
        v_fmt = "infografika"
    if v_fmt not in ALLOWED_VISUAL_FORMATS:
        v_fmt = "infografika" if tur_mode == "oddiy" else "rasm"

    v_desc = str(raw_viz.get("tavsif") or f"{sarlavha} uchun ko'rgazmali ko'rsatma").strip()
    v_prompt_en = ""
    if tur_mode == "professional" and v_fmt == "rasm":
        v_prompt_en = str(raw_viz.get("rasm_prompt_en") or "").strip()
        if not v_prompt_en:
            v_prompt_en = (
                f"Clean academic presentation visual illustrating {v_desc}, "
                f"modern editorial style, no text, no watermark"
            )

    layout = str(raw.get("joylashuv") or "").strip()
    if layout not in ALLOWED_LAYOUTS:
        if slide_type == "statistika":
            layout = "markazda_katta_raqam"
        elif slide_type in ("jadval", "timeline"):
            layout = "toliq_kenglikdagi_vizual"
        elif v_fmt == "rasm":
            layout = "matn_chapda_rasm_ongda" if index % 2 == 1 else "matn_ongda_rasm_chapda"
        else:
            layout = "ikki_ustun"

    return {
        "nomer": index,
        "tur": slide_type,
        "sarlavha": sarlavha,
        "tezislar": tezislar,
        "spiker_izohi": spiker_izohi,
        "vizual": {
            "format": v_fmt,
            "tavsif": v_desc,
            "rasm_prompt_en": v_prompt_en,
        },
        "joylashuv": layout,
    }


def _balance_slides_count(raw_slides: list[Any], target_count: int) -> list[dict[str, Any]]:
    valid_raw = [item for item in raw_slides if isinstance(item, dict)]
    if not valid_raw:
        valid_raw = [{"tur": "kontent", "sarlavha": "Asosiy mazmun", "tezislar": ["Asosiy tezis"]}]

    if len(valid_raw) > target_count:
        cover = valid_raw[0]
        ending = valid_raw[-1]
        middle = valid_raw[1:-1]
        needed_middle = max(0, target_count - 2)
        trimmed = [cover] + middle[:needed_middle] + ([ending] if target_count > 1 else [])
        return trimmed[:target_count]

    if len(valid_raw) < target_count:
        cover = valid_raw[0]
        ending = valid_raw[-1] if len(valid_raw) > 1 else {"tur": "xulosa", "sarlavha": "Xulosa", "tezislar": ["Asosiy xulosa"]}
        middle = valid_raw[1:-1] if len(valid_raw) > 2 else valid_raw[:1]
        expanded = list(middle)
        idx = 0
        while len(expanded) < max(0, target_count - 2):
            src = middle[idx % len(middle)]
            clone = json.loads(json.dumps(src, ensure_ascii=False))
            clone["sarlavha"] = _limit_words(f"{clone.get('sarlavha', 'Davomi')} (tahlil davomi)", 8)
            expanded.append(clone)
            idx += 1
        return ([cover] + expanded + [ending])[:target_count]

    return valid_raw


async def generate_slides(
    mavzu: str,
    muallif: str = "",
    muassasa: str = "",
    slayd_soni: int = 10,
    tahlil_json: dict[str, Any] | None = None,
    konsepsiya_json: dict[str, Any] | None = None,
    tur: str = "professional",
    daraja: str = "bakalavr",
    user_id: int | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """
    5-20 ta slayddan iborat taqdimot matni, spiker izohi va vizual ko'rsatmalarini qaytaradi.
    """
    cleaned_topic = " ".join((mavzu or "").strip().split())
    if len(cleaned_topic) < 2:
        raise ValueError("Mavzu matni juda qisqa yoki bo'sh.")

    try:
        target_slides = int(slayd_soni)
    except (TypeError, ValueError) as exc:
        raise ValueError("slayd_soni 5 dan 20 gacha butun son bo'lishi kerak.") from exc

    if not (5 <= target_slides <= 20):
        raise ValueError("slayd_soni 5 dan 20 gacha bo'lishi kerak.")

    if not isinstance(tahlil_json, dict) or not tahlil_json:
        raise ValueError("tahlil_json bo'sh bo'lmagan dict bo'lishi kerak.")
    if not isinstance(konsepsiya_json, dict) or not konsepsiya_json:
        raise ValueError("konsepsiya_json bo'sh bo'lmagan dict bo'lishi kerak.")

    mode = (tur or "professional").strip().lower()
    if mode not in ("oddiy", "professional"):
        mode = "professional"

    normalized_level = _normalize_daraja(daraja)
    author_clean = (muallif or "Muallif ko'rsatilmagan").strip()
    inst_clean = (muassasa or "Muassasa ko'rsatilmagan").strip()

    system_prompt = _build_slides_system_prompt(normalized_level)
    user_prompt = _build_slides_user_prompt(
        mavzu=cleaned_topic,
        muallif=author_clean,
        muassasa=inst_clean,
        slayd_soni=target_slides,
        tahlil_json=tahlil_json,
        konsepsiya_json=konsepsiya_json,
        tur=mode,
    )

    parsed: dict[str, Any] | None = None
    for attempt in range(2):
        try:
            prompt_to_send = (
                user_prompt
                if attempt == 0
                else _build_slides_user_prompt(
                    mavzu=cleaned_topic,
                    muallif=author_clean,
                    muassasa=inst_clean,
                    slayd_soni=target_slides,
                    tahlil_json=tahlil_json,
                    konsepsiya_json=konsepsiya_json,
                    tur=mode,
                    extra_hint=f"Aynan {target_slides} ta slayddan iborat to'g'ri JSON qaytaring.",
                )
            )
            parsed = await _request_text_json(system_prompt, prompt_to_send)
            break
        except json.JSONDecodeError as exc:
            if attempt == 1:
                raise TextGenerationError("Slaydlar JSON formatida qaytmadi.") from exc

    assert parsed is not None
    raw_slides = parsed.get("slaydlar")
    if not isinstance(raw_slides, list) or not raw_slides:
        raise TextGenerationError("'slaydlar' ro'yxati bo'sh yoki noto'g'ri.")

    if len(raw_slides) != target_slides:
        retry_prompt = _build_slides_user_prompt(
            mavzu=cleaned_topic,
            muallif=author_clean,
            muassasa=inst_clean,
            slayd_soni=target_slides,
            tahlil_json=tahlil_json,
            konsepsiya_json=konsepsiya_json,
            tur=mode,
            extra_hint=(
                f"Oldingi javobda {len(raw_slides)} ta slayd chiqdi. "
                f"Aynan {target_slides} ta slayd qaytaring; yetishmasa xulosa oldidan bo'lim qo'shing, ortiqchasini qisqartiring."
            ),
        )
        try:
            retry_parsed = await _request_text_json(system_prompt, retry_prompt)
            if isinstance(retry_parsed.get("slaydlar"), list) and retry_parsed["slaydlar"]:
                raw_slides = retry_parsed["slaydlar"]
        except json.JSONDecodeError:
            pass

    balanced_raw = _balance_slides_count(raw_slides, target_slides)
    normalized_slides = [
        _normalize_single_slide(
            raw=item,
            index=idx + 1,
            total=target_slides,
            mavzu=cleaned_topic,
            muallif=author_clean,
            muassasa=inst_clean,
            tur_mode=mode,
        )
        for idx, item in enumerate(balanced_raw)
    ]

    return {
        "mavzu": cleaned_topic,
        "muallif": author_clean,
        "muassasa": inst_clean,
        "slayd_soni": target_slides,
        "tur": mode,
        "slaydlar": normalized_slides,
    }



def _fallback_slides(mavzu: str, slayd_soni: int) -> list[dict]:
    count = max(3, min(int(slayd_soni or 7), 20))
    topic = (mavzu or "Taqdimot").strip()
    sections = [
        ("Kirish va mavzuning dolzarbligi", "Asosiy maqsad va vazifalar", [
            f"«{topic}» mavzusining nazariy va amaliy ahamiyati",
            "Zamonaviy sharoitda masalaning dolzarbligi",
            "Taqdimotning asosiy yo'nalishlari va maqsadi",
        ]),
        ("Asosiy tushunchalar va tasnif", "Tizimli yondashuv", [
            f"{topic} doirasidagi tayanch tushunchalar",
            "Asosiy guruhlar va o'zaro bog'liqliklar",
            "Tartibga solish va samaradorlik mezonlari",
        ]),
        ("Amaliy tahlil va ko'rsatkichlar", "Real holat va natijalar", [
            "Amaliy jarayonlardagi asosiy tendensiyalar",
            "Samaradorlikka ta'sir etuvchi omillar",
            "Ijobiy tajribalar va qiyosiy tahlil",
        ]),
        ("Muammolar va yechimlar", "Takomillashtirish yo'llari", [
            "Mavjud kamchiliklar va cheklovlar",
            "Raqamlashtirish va optimallashtirish imkoniyatlari",
            "Amaliy taklif va tavsiyalar",
        ]),
        ("Xulosa va istiqbollar", "Umumiy yakun", [
            f"«{topic}» bo'yicha asosiy xulosalar",
            "Kutilayotgan natijalar va rivojlanish istiqboli",
            "E'tiboringiz uchun rahmat",
        ]),
    ]
    result = []
    for idx in range(count):
        base_title, sub, pts = sections[idx % len(sections)]
        title = f"{topic} — {base_title}" if idx == 0 else (f"{idx + 1}. {base_title}" if idx < count - 1 else "Xulosa va takliflar")
        result.append({
            "title": title[:80],
            "subtitle": sub,
            "bullets": pts,
        })
    return result




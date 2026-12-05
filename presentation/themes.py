# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\presentation\themes.py
from __future__ import annotations

import re
from typing import Any

ALLOWED_FONTS: tuple[str, ...] = (
    "Calibri",
    "Arial",
    "Segoe UI",
    "Georgia",
    "Cambria",
    "Times New Roman",
)

_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def normalize_hex(value: Any, fallback: str = "#1E293B") -> str:
    s = str(value or "").strip()
    if not s.startswith("#") and re.fullmatch(r"[0-9A-Fa-f]{6}", s):
        s = f"#{s}"
    if _HEX_RE.match(s):
        return s.upper()
    return fallback.upper()


def is_valid_hex(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    return bool(_HEX_RE.match(value.strip()))


def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    clean = normalize_hex(hex_color).lstrip("#")
    r = int(clean[0:2], 16) / 255.0
    g = int(clean[2:4], 16) / 255.0
    b = int(clean[4:6], 16) / 255.0
    return r, g, b


def _relative_luminance(hex_color: str) -> float:
    r, g, b = _hex_to_rgb(hex_color)

    def _channel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(color_a: str, color_b: str) -> float:
    """Ikki HEX rang orasidagi WCAG kontrast nisbatini hisoblaydi (1.0 .. 21.0)."""
    l1 = _relative_luminance(color_a)
    l2 = _relative_luminance(color_b)
    lighter = max(l1, l2)
    darker = min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def has_sufficient_contrast(fg_hex: str, bg_hex: str, min_ratio: float = 4.5) -> bool:
    if not (is_valid_hex(fg_hex) and is_valid_hex(bg_hex)):
        return False
    return contrast_ratio(fg_hex, bg_hex) >= min_ratio


def ensure_contrasting_text(text_hex: str, bg_hex: str, min_ratio: float = 4.5) -> str:
    """Matn va fon kontrasti 4.5:1 dan kam bo'lsa, o'qiladigan qora/oq yoki to'q/yorug' rang qaytaradi."""
    bg_norm = normalize_hex(bg_hex, "#FFFFFF")
    txt_norm = normalize_hex(text_hex, "#0F172A")
    if contrast_ratio(txt_norm, bg_norm) >= min_ratio:
        return txt_norm
    dark_candidate = "#0F172A"
    light_candidate = "#FFFFFF"
    if contrast_ratio(dark_candidate, bg_norm) >= min_ratio:
        return dark_candidate
    if contrast_ratio(light_candidate, bg_norm) >= min_ratio:
        return light_candidate
    return dark_candidate if contrast_ratio(dark_candidate, bg_norm) >= contrast_ratio(light_candidate, bg_norm) else light_candidate


THEMES: dict[str, dict[str, Any]] = {
    "ilmiy": {
        "nomi": "Ilmiy minimal",
        "uslub": "minimal",
        "ranglar": {
            "asosiy": "#1E3A8A",
            "ikkilamchi": "#64748B",
            "fon": "#F8FAFC",
            "matn": "#0F172A",
            "urgu": "#0284C7",
        },
        "shriftlar": {
            "sarlavha": "Segoe UI",
            "matn": "Calibri",
        },
        "olchamlar": {
            "sarlavha_pt": 40,
            "matn_pt": 20,
            "izoh_pt": 12,
        },
        "ikonka_uslubi": "chiziqli_aniq",
        "grafik_uslubi": "akademik_toza",
        "rasm_uslubi": "ilmiy_sxema_minimal",
        "layout": {
            "muqova": "chap_matn_ong_vizual",
            "kontent": "matn_chapda_rasm_ongda",
            "statistika": "markazda_katta_raqam",
            "xulosa": "ikki_ustun",
        },
    },
    "texnologik": {
        "nomi": "Texnologik futuristik",
        "uslub": "futuristik",
        "ranglar": {
            "asosiy": "#38BDF8",
            "ikkilamchi": "#94A3B8",
            "fon": "#0B1120",
            "matn": "#F8FAFC",
            "urgu": "#A855F7",
        },
        "shriftlar": {
            "sarlavha": "Segoe UI",
            "matn": "Arial",
        },
        "olchamlar": {
            "sarlavha_pt": 40,
            "matn_pt": 20,
            "izoh_pt": 12,
        },
        "ikonka_uslubi": "neon_vektor",
        "grafik_uslubi": "zamaviy_qorongu",
        "rasm_uslubi": "futuristik_3d_vizual",
        "layout": {
            "muqova": "toliq_kenglikdagi_vizual",
            "kontent": "matn_ongda_rasm_chapda",
            "statistika": "markazda_katta_raqam",
            "xulosa": "ikki_ustun",
        },
    },
    "biznes": {
        "nomi": "Biznes korporativ",
        "uslub": "corporate",
        "ranglar": {
            "asosiy": "#1B365D",
            "ikkilamchi": "#475569",
            "fon": "#FFFFFF",
            "matn": "#0F172A",
            "urgu": "#C59B27",
        },
        "shriftlar": {
            "sarlavha": "Calibri",
            "matn": "Calibri",
        },
        "olchamlar": {
            "sarlavha_pt": 40,
            "matn_pt": 20,
            "izoh_pt": 12,
        },
        "ikonka_uslubi": "korporativ_tekis",
        "grafik_uslubi": "biznes_hisobot",
        "rasm_uslubi": "ofis_va_strategiya",
        "layout": {
            "muqova": "matn_chapda_rasm_ongda",
            "kontent": "matn_chapda_rasm_ongda",
            "statistika": "markazda_katta_raqam",
            "xulosa": "ikki_ustun",
        },
    },
    "tibbiyot": {
        "nomi": "Tibbiyot toza",
        "uslub": "clean",
        "ranglar": {
            "asosiy": "#0F766E",
            "ikkilamchi": "#4B5563",
            "fon": "#FFFFFF",
            "matn": "#111827",
            "urgu": "#15803D",
        },
        "shriftlar": {
            "sarlavha": "Segoe UI",
            "matn": "Calibri",
        },
        "olchamlar": {
            "sarlavha_pt": 40,
            "matn_pt": 20,
            "izoh_pt": 12,
        },
        "ikonka_uslubi": "tibbiy_aniq",
        "grafik_uslubi": "klinik_ko'rsatkich",
        "rasm_uslubi": "tibbiy_ilmiy_vizual",
        "layout": {
            "muqova": "matn_chapda_rasm_ongda",
            "kontent": "matn_chapda_rasm_ongda",
            "statistika": "markazda_katta_raqam",
            "xulosa": "ikki_ustun",
        },
    },
    "tarixiy": {
        "nomi": "Tarixiy klassik",
        "uslub": "klassik",
        "ranglar": {
            "asosiy": "#5C2C16",
            "ikkilamchi": "#6E473B",
            "fon": "#FBF5E6",
            "matn": "#29170E",
            "urgu": "#881337",
        },
        "shriftlar": {
            "sarlavha": "Georgia",
            "matn": "Times New Roman",
        },
        "olchamlar": {
            "sarlavha_pt": 40,
            "matn_pt": 20,
            "izoh_pt": 12,
        },
        "ikonka_uslubi": "klassik_gravura",
        "grafik_uslubi": "xronologik_klassik",
        "rasm_uslubi": "tarixiy_arxiv_uslub",
        "layout": {
            "muqova": "matn_chapda_rasm_ongda",
            "kontent": "matn_ongda_rasm_chapda",
            "statistika": "ikki_ustun",
            "xulosa": "ikki_ustun",
        },
    },
    "ijtimoiy": {
        "nomi": "Ijtimoiy iliq",
        "uslub": "iliq",
        "ranglar": {
            "asosiy": "#1D4ED8",
            "ikkilamchi": "#57534E",
            "fon": "#FFFBEB",
            "matn": "#1C1917",
            "urgu": "#EA580C",
        },
        "shriftlar": {
            "sarlavha": "Segoe UI",
            "matn": "Arial",
        },
        "olchamlar": {
            "sarlavha_pt": 40,
            "matn_pt": 20,
            "izoh_pt": 12,
        },
        "ikonka_uslubi": "do'stona_yumaloq",
        "grafik_uslubi": "ijtimoiy_infografika",
        "rasm_uslubi": "hayotiy_sahnalar",
        "layout": {
            "muqova": "matn_chapda_rasm_ongda",
            "kontent": "matn_chapda_rasm_ongda",
            "statistika": "markazda_katta_raqam",
            "xulosa": "ikki_ustun",
        },
    },
}

_TOPIC_ALIAS_MAP: dict[str, str] = {
    "ilmiy": "ilmiy",
    "ilm": "ilmiy",
    "akademik": "ilmiy",
    "fan": "ilmiy",
    "ta'lim": "ilmiy",
    "talim": "ilmiy",
    "texnologik": "texnologik",
    "texnologiya": "texnologik",
    "it": "texnologik",
    "ai": "texnologik",
    "sun'iy intellekt": "texnologik",
    "dasturlash": "texnologik",
    "biznes": "biznes",
    "moliya": "biznes",
    "iqtisod": "biznes",
    "iqtisodiyot": "biznes",
    "korporativ": "biznes",
    "tibbiyot": "tibbiyot",
    "tibbiy": "tibbiyot",
    "sog'liq": "tibbiyot",
    "soglik": "tibbiyot",
    "salomatlik": "tibbiyot",
    "tarixiy": "tarixiy",
    "tarix": "tarixiy",
    "madaniyat": "tarixiy",
    "ijtimoiy": "ijtimoiy",
    "jamiyat": "ijtimoiy",
    "ijtimoiy himoya": "ijtimoiy",
}


def resolve_theme_key(mavzu_turi: str | None) -> str:
    raw = (mavzu_turi or "").strip().lower()
    if raw in THEMES:
        return raw
    for key, theme_key in _TOPIC_ALIAS_MAP.items():
        if key == raw or (len(key) >= 3 and key in raw):
            return theme_key
    return "ilmiy"


def select_theme(mavzu_turi: str | None) -> dict[str, Any]:
    """Mavzu turiga mos preset dizayn temasini qaytaradi (Gemini chaqirmaydi)."""
    key = resolve_theme_key(mavzu_turi)
    return dict(THEMES[key])

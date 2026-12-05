# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\prompts\design.py
from __future__ import annotations

DESIGN_SYSTEM_EXTRA: str = (
    "Siz taqdimot dizayneri ekansiz. Faqat JSON qaytaring. Ranglar HEX formatda. "
    "Shriftlar faqat: Calibri, Arial, Segoe UI, Georgia, Cambria, Times New Roman."
)

DESIGN_USER_TEMPLATE: str = """MAVZU: {mavzu}
MAVZU TURI: {mavzu_turi}
FOYDALANUVCHI TILAGI: {istak}
Shu mavzu ruhiyatiga mos dizayn tizimini yarating (ilmiy - minimal; IT - futuristik; biznes - corporate; tibbiyot - clean; tarix - klassik):
{"nomi": "", "uslub": "", "ranglar": {"asosiy": "#", "ikkilamchi": "#", "fon": "#", "matn": "#", "urgu": "#"}, "shriftlar": {"sarlavha": "", "matn": ""}, "olchamlar": {"sarlavha_pt": 40, "matn_pt": 20, "izoh_pt": 12}, "ikonka_uslubi": "", "grafik_uslubi": "", "rasm_uslubi": "", "layout": {"muqova": "", "kontent": "", "statistika": "", "xulosa": ""}}
Sarlavha 36-44 pt, asosiy matn 18-24 pt, izoh 12-14 pt oralig'ida bo'lsin. Matn va fon kontrasti yuqori bo'lsin."""

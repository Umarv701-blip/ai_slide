# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\prompts\crossword.py
from __future__ import annotations

CROSSWORD_SYSTEM_EXTRA: str = (
    "Siz krossvord tuzuvchisiz. Javob so'zlari mavzu terminlari bo'lsin."
)

CROSSWORD_USER_TEMPLATE: str = """MAVZU: {mavzu}  DARAJA: {daraja}  TERMINLAR: {terminlar}
{soz_soni} ta termin tanlang va JSON qaytaring:
{"sozlar": [{"javob": "ALGORITM", "savol": "ta'rif yoki savol, javobning o'zini o'z ichiga olmasin"}]}
Javob qoidalari: faqat bosh lotin harflari A-Z, bo'sh joy, tire va apostrof (o', g', ' belgilari) bo'lmasin; 4-12 harf; umumiy harflar (A, E, I, O, R, N, T, S) ko'p bo'lsin, shunda so'zlar kesishsin. Apostrofli so'zlarni tanlamang. Savollar aniq, bir ma'noli va 15 so'zdan oshmasin."""

# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\prompts\quiz.py
from __future__ import annotations

QUIZ_SYSTEM_EXTRA: str = (
    "Siz test tuzuvchi pedagogsiz. Har savolda aynan bitta to'g'ri javob bo'lsin. "
    "Noto'g'ri variantlar ishonarli bo'lsin, ammo aniq noto'g'ri. "
    "'Barchasi to'g'ri', 'Hech biri' variantlaridan foydalanmang."
)

QUIZ_USER_TEMPLATE: str = """MAVZU: {mavzu}  DARAJA: {daraja}  TAHLIL: {tahlil_json}
Aynan 20 ta test yarating: 5 ta oson (esdan chiqarish, ta'rif), 7 ta o'rta (tushunish, taqqoslash), 8 ta qiyin (tahlil, vaziyatga qo'llash, sabab-oqibat). Qiyin savollar qisqa holat/misol asosida bo'lsin. JSON:
{"testlar": [{"nomer": 1, "daraja": "oson | orta | qiyin", "savol": "", "variantlar": {"A": "", "B": "", "C": "", "D": ""}, "javob": "B", "izoh": "nega aynan shu javob to'g'ri, 1-2 gap"}]}
Qoidalar: to'g'ri javoblar A, B, C, D orasida teng taqsimlansin (har biri 4-6 marta). Savollar mavzuning turli jihatlarini qoplasin, takrorlanmasin. Savol 250 belgidan, har variant 95 belgidan, izoh 190 belgidan oshmasin. Faktlar faqat tahlildan."""

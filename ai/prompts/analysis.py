# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\prompts\analysis.py
from __future__ import annotations

ANALYSIS_SYSTEM_EXTRA: str = (
    'Vazifangiz: berilgan mavzuni chuqur tahlil qilib, boshqa modullar '
    '(taqdimot, referat, test, krossvord, infografika) ishlatadigan yagona tahlil bazasini tayyorlash. '
    'Mavzu zararli, noqonuniy yoki mazmunsiz bo\'lsa: {"yaroqli": false, "sabab": "qisqa izoh"} qaytaring.'
)

ANALYSIS_USER_TEMPLATE: str = """MAVZU: {mavzu}
DARAJA: {daraja}
Shu mavzuni tahlil qiling va quyidagi tuzilmadagi JSON qaytaring:
{
 "yaroqli": true,
 "mavzu_nomi": "mavzuning aniq formulasi",
 "soha": "fan yoki yo'nalish",
 "mazmuni": "3-4 gap",
 "dolzarbligi": "3-4 gap",
 "asosiy_muammo": "1-2 gap",
 "muammolar": ["3-5 ta"],
 "sabablar": ["3-5 ta"],
 "oqibatlar": ["3-5 ta"],
 "yechimlar": ["3-5 ta amaliy yechim"],
 "kuchli_tomonlari": ["2-4 ta"],
 "zaif_tomonlari": ["2-4 ta"],
 "xalqaro_tajriba": [{"davlat": "", "tajriba": "1-2 gap", "tekshirish_kerak": false}],
 "ozbekiston": {"mavjud_holat": "2-3 gap", "muammolar": ["2-3 ta"], "huquqiy_asoslar": [{"nomi": "", "izoh": "", "tekshirish_kerak": true}], "imkoniyatlar": ["2-3 ta"]},
 "kelajak_tendensiyalari": ["3-4 ta"],
 "statistika": [{"korsatkich": "", "qiymat": "", "yil": "", "manba": "", "tekshirish_kerak": false, "eskirish_xavfi": false}],
 "terminlar": [{"termin": "", "izoh": "oddiy tilda 1-2 gap"}],
 "kalit_sozlar": ["8-10 ta"],
 "bahsli_jihatlar": ["1-3 ta"],
 "mavzu_turi": "ilmiy | texnologik | biznes | tibbiyot | tarixiy | ijtimoiy | boshqa",
 "tijoriy_mi": false
}
Talablar: 'terminlar' da 10-12 ta termin bo'lsin. 'statistika' da faqat ishonchli bilgan 3-5 ta ko'rsatkich bo'lsin; ishonchingiz komil bo'lmasa ro'yxatni qisqa yoki bo'sh [] qoldiring."""

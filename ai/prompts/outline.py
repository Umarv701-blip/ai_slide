# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\prompts\outline.py
from __future__ import annotations

OUTLINE_SYSTEM_EXTRA: str = (
    "Siz ilmiy rahbarsiz. Mundarija mantiqan izchil, boblar bir-birini to'ldiradigan "
    "va takrorlanmaydigan bo'lsin."
)

OUTLINE_USER_TEMPLATE: str = """MAVZU: {mavzu}  ISH TURI: {tur}  DARAJA: {daraja}
TAHLIL: {tahlil_json}  KONSEPSIYA: {konsepsiya_json}
JSON qaytaring:
{
 "kirish_elementlari": {"dolzarblik": "", "muammo": "", "maqsad": "", "vazifalar": ["3-5 ta"], "obyekt": "", "predmet": "", "usullar": ["3-4 ta"], "ilmiy_yangilik": "faqat diplom uchun, kursda ''", "amaliy_ahamiyat": ""},
 "mundarija": [
  {"bolim": "Kirish", "izoh": "nima yoritiladi, 1-2 gap"},
  {"bolim": "I bob. ...", "izoh": "", "paragraflar": [{"nomer": "1.1", "sarlavha": "", "yoritiladi": "1-2 gap"}, {"nomer": "1.2", ...}, {"nomer": "1.3", ...}]},
  {"bolim": "II bob. ...", "paragraflar": [3 ta]},
  {"bolim": "III bob. ...", "paragraflar": [3 ta]},
  {"bolim": "Xulosa", "izoh": ""},
  {"bolim": "Taklif va tavsiyalar", "izoh": ""},
  {"bolim": "Foydalanilgan adabiyotlar", "izoh": "taxminiy adabiyot turlari va soni"},
  {"bolim": "Ilovalar", "izoh": "qanday ilovalar mumkin: jadval, anketa, diagramma, ..."}
 ]
}
Boblar mantiqi: I bob nazariy asoslar, II bob tahlil va amaliy holat (O'zbekiston), III bob muammolar, yechimlar va takliflar. Diplom ishida tahlil chuqurroq va 'ilmiy_yangilik' to'ldirilsin."""

# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\prompts\concept.py
from __future__ import annotations

CONCEPT_SYSTEM_EXTRA: str = (
    "Vazifangiz: berilgan tahlil asosida butun loyiha tayanadigan yagona konsepsiya zanjirini qurish. "
    "Faqat tahlil_json dagi ma'lumotlardan foydalaning."
)

CONCEPT_USER_TEMPLATE: str = """TAHLIL: {tahlil_json}
DARAJA: {daraja}
Quyidagi JSON ni qaytaring:
{
 "bosh_tezis": "butun loyihaning bitta jumlalik asosiy g'oyasi",
 "zanjir": {
  "muammo": {"sarlavha": "", "mazmun": "2-3 gap"},
  "sabab": {"sarlavha": "", "mazmun": "2-3 gap"},
  "tasir": {"sarlavha": "", "mazmun": "2-3 gap"},
  "yechim": {"sarlavha": "", "mazmun": "2-3 gap"},
  "natija": {"sarlavha": "", "mazmun": "2-3 gap"},
  "kelajak": {"sarlavha": "", "mazmun": "2-3 gap"}
 },
 "asosiy_xulosa": "1-2 gap",
 "kalit_raqamlar": [{"korsatkich": "", "qiymat": "", "yil": "", "manba": ""}],
 "yagona_terminlar": ["tahlildagi eng muhim 5-7 termin (aynan o'sha yozilishda)"],
 "ohang": "akademik | ilhomlantiruvchi | amaliy"
}
Qoidalar: zanjir bo'g'inlari mantiqan bir-biridan kelib chiqsin (sabab muammoni, yechim sababni bartaraf etsin, natija yechimdan chiqsin). 'kalit_raqamlar' faqat tahlildagi statistikadan olinsin; yangi raqam qo'shmang; bo'lmasa []."""

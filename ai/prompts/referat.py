# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\prompts\referat.py
from __future__ import annotations

REFERAT_PLAN_SYSTEM_EXTRA: str = (
    "Vazifangiz: akademik referat uchun aniq mantiqiy reja tuzish. "
    "Faqat TAHLIL va KONSEPSIYA ma'lumotlariga tayaning va faqat to'g'ri JSON qaytaring."
)

REFERAT_PLAN_USER_TEMPLATE: str = """MAVZU: {mavzu}  DARAJA: {daraja}  HAJM: {hajm_bet} bet (~{soz_soni} so'z)
TAHLIL: {tahlil_json}  KONSEPSIYA: {konsepsiya_json}
Referat rejasini JSON qiling:
{"bolimlar": [{"kod": "kirish | bob1 | bob2 | bob3 | bob4 | xulosa", "sarlavha": "", "tarkib": ["yoritiladigan 3-4 ta kichik mavzu"], "maqsad_soz": 0}]}
Tuzilma: Kirish (dolzarblik, muammo, maqsad, vazifalar, obyekt, predmet); 1-bob Nazariy asoslar; 2-bob Amaliy tahlil; 3-bob Muammolar va yechimlar; 4-bob O'zbekiston tajribasi yoki amaliy misollar; Xulosa. Bobning kichik mavzulari takrorlanmasin."""

REFERAT_SECTION_SYSTEM_EXTRA: str = (
    "Siz akademik muharrirsiz. Matnni ravon, mantiqiy bog'langan paragraflar bilan yozing. "
    "Ro'yxat va sarlavhalarni matn ichida ishlatmang. Faktni faqat tahlildagi ma'lumotdan oling."
)

REFERAT_SECTION_USER_TEMPLATE: str = """MAVZU: {mavzu}  BO'LIM: {bolim_sarlavha}  KICHIK MAVZULAR: {tarkib}
TAHLIL: {tahlil_json}  KONSEPSIYA: {konsepsiya_json}
OLDINGI BO'LIM XULOSASI (mantiqiy bog'lanish uchun): {oldingi_qisqacha}
Taxminan {maqsad_soz} so'zlik to'liq matn yozing. JSON: {"matn": ["1-paragraf", "2-paragraf", ...], "qisqacha": "bu bo'lim mazmuni 2 gapda"}
Kirish bo'limi uchun dolzarblik, muammo, maqsad, vazifalar (3-4 ta), obyekt va predmetni alohida paragraflarda yozing."""

REFERAT_REFERENCES_SYSTEM_EXTRA: str = (
    "Faqat mavjudligiga to'liq ishonadigan manbalarni (rasmiy hujjat, mashhur kitob, tashkilot hisoboti) yozing. "
    "Aniq muallif, nashr yili va nomini bilmasangiz, manba to'qimang."
)

REFERAT_REFERENCES_USER_TEMPLATE: str = (
    "MAVZU: {mavzu}. 8-12 ta adabiyot ro'yxatini JSON qiling: "
    "{\"adabiyotlar\": [{\"matn\": \"GOST uslubida\", \"turi\": \"rasmiy hujjat | kitob | maqola | hisobot | veb-sayt\", \"tekshirish_kerak\": true}]}. "
    "Ishonchingiz komil bo'lmagan manba uchun faqat tur va nomni bering va 'tekshirish_kerak': true qo'ying."
)

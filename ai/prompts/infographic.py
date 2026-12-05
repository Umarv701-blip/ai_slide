from __future__ import annotations

INFOGRAPHIC_SYSTEM_EXTRA: str = (
    "Siz infografika muallifisiz. Matnlar juda qisqa va yodda qoladigan bo'lsin."
)

INFOGRAPHIC_USER_TEMPLATE: str = """MAVZU: {mavzu}  TAHLIL: {tahlil_json}  KONSEPSIYA: {konsepsiya_json}
Aynan 7 blokdan iborat JSON qaytaring, tartib: Muammo, Sabab, Fakt/statistika, Yechim, Natija, O'zbekiston, Kelajak:
{"sarlavha": "infografika umumiy sarlavhasi (8 so'zgacha)",
 "bloklar": [{"tur": "muammo | sabab | statistika | yechim | natija | ozbekiston | kelajak",
   "sarlavha": "3 so'zgacha",
   "faktlar": ["1-2 ta qisqa fakt, har biri 10 so'zgacha"],
   "ikonka_goyasi": "qisqa tavsif",
   "ikonka_emoji": "bitta mos emoji",
   "grafik_turi": "karta | ustunli | doira | chiziqli | taqqoslash | timeline | yoq",
   "grafik_malumot": [{"nomi": "", "qiymat": 0}],
   "qisqa_matn": "25 so'zdan oshmasin"}]}
Raqam va faktlar faqat tahlildan (yili va manbasi bilan). 'grafik_malumot' faqat haqiqiy tahlil raqami bo'lsa to'ldirilsin, aks holda [] va grafik_turi 'karta' yoki 'yoq'."""

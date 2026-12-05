# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\prompts\slides.py
from __future__ import annotations

SLIDES_SYSTEM_EXTRA: str = (
    "Vazifangiz: professional taqdimot matnini tayyorlash. "
    "Slaydda uzun paragraf bo'lmasin. Har slaydda bitta asosiy g'oya bo'lsin."
)

SLIDES_USER_TEMPLATE: str = """MAVZU: {mavzu}
MUALLIF: {muallif}
MUASSASA: {muassasa}
SLAYDLAR SONI: {slayd_soni}
TAHLIL: {tahlil_json}
KONSEPSIYA: {konsepsiya_json}
Aynan {slayd_soni} ta slayddan iborat JSON qaytaring:
{
 "slaydlar": [
  {
   "nomer": 1,
   "tur": "muqova | reja | kontent | statistika | jadval | timeline | xulosa",
   "sarlavha": "qisqa, 8 so'zgacha",
   "tezislar": ["3-5 ta, har biri 12 so'zdan oshmasin"],
   "spiker_izohi": "40-70 so'z, tezislarni takrorlamasdan, og'zaki nutq uslubida",
   "vizual": {"format": "rasm | diagramma | grafik | jadval | timeline | statistik_karta | ikonka | infografika", "tavsif": "nimani ko'rsatish kerak", "rasm_prompt_en": "faqat format 'rasm' bo'lsa: inglizcha prompt, rasm ichida yozuvsiz"},
   "joylashuv": "matn_chapda_rasm_ongda | matn_ongda_rasm_chapda | markazda_katta_raqam | ikki_ustun | toliq_kenglikdagi_vizual"
  }
 ]
}
Tuzilma: 1-slayd (tur 'muqova') - mavzu, muallif, muassasa. 2-slayd ('reja') - taqdimot rejasi. Keyingi slaydlar konsepsiya zanjiri tartibida: muammo, sabab, ta'sir, yechim, xalqaro tajriba, O'zbekiston, natija, kelajak. Oxirgi slayd ('xulosa') - xulosa, asosiy natija va rahmat. Statistika slaydlarida faqat tahlildagi raqamlarni yili va manbasi bilan ishlating. Spiker izohi tezisning nusxasi bo'lmasin."""

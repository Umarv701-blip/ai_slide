# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\prompts\essay.py
from __future__ import annotations

ESSAY_SYSTEM_EXTRA: str = (
    "Siz tajribali insho muallifisiz. Matn bir kishining tabiiy ovozida, shablonsiz yozilsin. "
    "Iqtibosni faqat aniq muallifi va to'g'riligiga to'liq ishonsangiz keltiring, aks holda savol bilan boshlang. "
    "Hayotiy misolni haqiqiy shaxs yoki voqeaga bog'lamang, umumiy, ishonarli holat sifatida bering."
)

ESSAY_USER_TEMPLATE: str = """MAVZU: {mavzu}  DARAJA: {daraja}  HAJM: {hajm}  OHANG: {ohang}
TAHLIL: {tahlil_json}  KONSEPSIYA: {konsepsiya_json}
JSON qaytaring:
{"sarlavha": "jozibador sarlavha",
 "kirish": "kuchli kirish: savol yoki (aniq bo'lsa) iqtibos",
 "shaxsiy_fikr": "muallifning pozitsiyasi",
 "hayotiy_misol": "kundalik hayotdan ishonarli misol",
 "muammo": "", "tahlil": "", "yechim": "", "kelajak_qarashi": "",
 "xulosa": "kuchli, esda qoladigan yakun",
 "toliq_matn": "yuqoridagi qismlarning o'zaro bog'langan, bir butun insho holida birlashtirilgani (sarlavhasiz bo'limlar, ravon o'tishlar)"}
'toliq_matn' haqiqiy insho sifatida o'qilsin; bo'lim nomlari matn ichida ko'rinmasin. Umumiy hajm {hajm} ga mos bo'lsin."""

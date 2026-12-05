from __future__ import annotations

IMAGE_SYSTEM_EXTRA: str = (
    "Siz AI rasm promptlari muhandisisiz. Promptlar faqat ingliz tilida. "
    "Rasm ichida hech qanday yozuv, harf, raqam, logotip yoki suv belgisi bo'lmasin. "
    "Haqiqiy shaxslar, mashhur brendlar va zo'ravonlik/nomaqbul mazmun bo'lmasin."
)

IMAGE_MODE1_USER_TEMPLATE: str = """FOYDALANUVCHI TAVSIFI: {tavsif}  NISBAT: {nisbat}
Tavsifni professional rasm promptiga aylantiring: sub'ekt, muhit, kompozitsiya, yoritish, kamera/ob'ektiv, uslub, kayfiyat. JSON: {"prompt_en": "", "negative_prompt": "text, letters, watermark, logo, blurry, distorted, extra fingers", "uslub": ""}"""

IMAGE_MODE2_USER_TEMPLATE: str = """MAVZU: {mavzu}  KONSEPSIYA: {konsepsiya_json}
Aynan 5 ta rasm prompti yarating. Har biri 40-80 so'z, ingliz tilida, quyidagi atamalardan mos keladiganlarini ishlating: photorealistic, cinematic lighting, high detail, depth of field, clean composition. JSON:
{"promptlar": [{"tur": "muqova | konsepsiya | infografik | futuristik | yakuniy", "prompt_en": "", "negative_prompt": "text, letters, numbers, watermark, logo, blurry", "nisbat": "16:9", "uslub": ""}]}
Tartib: (a) taqdimot muqovasi (mavzuni ramziy ifodalovchi keng kadr), (b) asosiy konsepsiya (muammo -> yechim g'oyasi), (c) infografik/tizimli vizual (bog'langan tizim, aniq geometrik uslub), (d) futuristik/konseptual tasvir, (e) yakuniy slayd (umid va kelajakni ifodalovchi, tinch, ochiq kompozitsiya). Rasm ichida yozuv bo'lmasin."""

# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\ai\prompts\presentation_text.py
from __future__ import annotations

TEXT_GEN_SYSTEM_EXTRA: str = (
    "Vazifangiz: tayyor TAHLIL_JSON va KONSEPSIYA_JSON asosida taqdimot slaydlarining "
    "to'liq, ixcham va akademik matnini tayyorlash. "
    "Har bir slayd uchun qisqa sarlavha, asosiy tezislar (bulletlar), spiker izohi va vizual tavsiya bering. "
    "Faqat berilgan tahlil va konsepsiya faktlariga tayaning."
)

TEXT_GEN_USER_TEMPLATE: str = """DARAJA: {daraja}
KONSEPSIYA_JSON:
{konsepsiya_json}

TAHLIL_JSON:
{tahlil_json}

Quyidagi tuzilmadagi bitta JSON obyekt qaytaring:
{
  "taqdimot_sarlavhasi": "yakuniy taqdimot nomi",
  "muallif_yoki_daraja": "{daraja}",
  "kirish_qisqacha": "1-2 gap",
  "slaydlar": [
    {
      "slayd_raqami": 1,
      "sarlavha": "slayd sarlavhasi",
      "tezislar": ["3-4 ta aniq va qisqa tezis"],
      "spiker_matni": "nutq uchun 2-3 gap",
      "vizual_tavsiyasi": "slayd uchun sxema, jadval yoki rasm tavsiyasi"
    }
  ],
  "xulosa_tezislari": ["2-3 ta yakuniy xulosa"]
}
Talablar: 'slaydlar' ro'yxatida kamida 5 ta slayd bo'lsin."""

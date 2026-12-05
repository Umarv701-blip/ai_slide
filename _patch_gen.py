import pathlib

p = pathlib.Path("ai/text_generator.py")
lines = p.read_text(encoding="utf-8-sig").splitlines()
n = 0
for i, l in enumerate(lines):
    if i < 580:
        continue
    indent = l[: len(l) - len(l.lstrip())]
    if "12 <= target_slides <= 15" in l:
        lines[i] = l.replace("12 <= target_slides <= 15", "5 <= target_slides <= 20")
        n += 1
    elif "slayd_soni faqat 12" in l:
        lines[i] = indent + 'raise ValueError("slayd_soni 5 dan 20 gacha bo\'lishi kerak.")'
        n += 1
    elif "12 dan 15 gacha" in l:
        lines[i] = l.replace("12 dan 15 gacha", "5 dan 20 gacha")
        n += 1
    elif "12-15 ta slayd" in l:
        lines[i] = l.replace("12-15 ta slayd", "5-20 ta slayd")
        n += 1
p.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("TEXT_GENERATOR_CHANGED_LINES:", n)

b = pathlib.Path("bot.py")
src = b.read_text(encoding="utf-8-sig")
old_t = "tahlil_json={},"
old_k = "konsepsiya_json={},"
new_t = 'tahlil_json={"mavzu": topic, "yonalish": "Mavzuni tizimli, ketma-ket va aniq faktlar bilan yoritish", "slayd_soni": slide_count},'
new_k = 'konsepsiya_json={"maqsad": f"{topic} mavzusida mantiqiy va tushunarli taqdimot", "tuzilma": "kirish, asosiy qismlar, xulosa"},'
ok_t = old_t in src
ok_k = old_k in src
src = src.replace(old_t, new_t, 1).replace(old_k, new_k, 1)
b.write_text(src, encoding="utf-8")
print("BOT_PATCHED:", ok_t, ok_k)

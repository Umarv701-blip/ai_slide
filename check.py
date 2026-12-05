# C:\Users\Iskandar\slaydoqim_bot\ai_slide_bot\check.py
import ast, importlib, inspect, sys, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

print("== 1. __init__.py ==")
for pkg in ("ai", "presentation", "handlers", "documents"):
    ok = (ROOT / pkg / "__init__.py").exists()
    print("OK   " if ok else "YO'Q ", f"{pkg}\\__init__.py")

print("\n== 2. bot.py sintaksisi ==")
try:
    ast.parse((ROOT / "bot.py").read_text(encoding="utf-8"))
    print("OK   bot.py")
except SyntaxError as e:
    print("XATO bot.py:", e)

print("\n== 3. Importlar ==")
for name in ["keyboards", "database", "ai.text_generator",
             "presentation.pptx_generator", "documents",
             "documents.docx_builder", "ai.doc_generator",
             "handlers.documents"]:
    try:
        importlib.import_module(name)
        print("OK   ", name)
    except Exception:
        print("XATO ", name)
        traceback.print_exc(limit=3)

print("\n== 4. Kerakli nomlar ==")
NEEDED = {
    "keyboards": ["ALL_MENU_BUTTONS", "BTN_ARTICLE", "BTN_COURSEWORK", "BTN_DIPLOMA",
                  "BTN_ESSAY", "BTN_INDEPENDENT_WORK", "BTN_REFERAT", "BTN_THESIS",
                  "main_menu_keyboard"],
    "database": ["add_file", "change_balance", "get_balance", "InsufficientBalanceError"],
}
for mod, names in NEEDED.items():
    try:
        m = importlib.import_module(mod)
    except Exception:
        continue
    for n in names:
        print("OK   " if hasattr(m, n) else "YO'Q ", f"{mod}.{n}")

print("\n== 5. database imzolari ==")
try:
    import database
    for fn in ("change_balance", "add_file", "get_balance"):
        print(fn, inspect.signature(getattr(database, fn)))
except Exception as e:
    print("XATO:", e)

print("\n== 6. bot.py da user_locks ==")
txt = (ROOT / "bot.py").read_text(encoding="utf-8")
print("OK   defaultdict" if "defaultdict" in txt else "DIQQAT: user_locks defaultdict emas")
import ast
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {".venv", "venv", "__pycache__", ".git", "node_modules"}
BTN_RE = re.compile(r"\bBTN_[A-Z0-9_]+\b")

def py_files():
    for p in ROOT.rglob("*.py"):
        if not any(part in SKIP for part in p.parts):
            yield p

def main() -> int:
    errors = 0
    start_handlers = []
    poll_handlers = []
    routers = []
    btn_defined: set[str] = set()
    btn_used: dict[str, list[str]] = defaultdict(list)

    for path in py_files():
        rel = path.relative_to(ROOT)
        src = path.read_text(encoding="utf-8-sig", errors="replace")
        try:
            compile(src, str(path), "exec")
            tree = ast.parse(src)
        except SyntaxError as e:
            print(f"❌ SINTAKSIS {rel}:{e.lineno}: {e.msg}")
            errors += 1
            continue

        if path.name == "keyboards.py":
            for node in tree.body:
                if isinstance(node, ast.Assign):
                    for t in node.targets:
                        if isinstance(t, ast.Name) and t.id.startswith("BTN_"):
                            btn_defined.add(t.id)

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for d in node.decorator_list:
                    seg = ast.get_source_segment(src, d) or ""
                    loc = f"{rel}:{node.lineno} ({node.name})"
                    if "CommandStart" in seg or re.search(r"Command\(\s*['\"]start['\"]", seg):
                        start_handlers.append(loc)
                    if "poll_answer" in seg:
                        poll_handlers.append(f"{loc}  <- {seg}")
                    for b in BTN_RE.findall(seg):
                        btn_used[b].append(loc)
            if isinstance(node, ast.Call):
                seg = ast.get_source_segment(src, node) or ""
                if isinstance(node.func, ast.Attribute):
                    if node.func.attr == "include_router":
                        routers.append(f"{rel}:{node.lineno}  {seg}")
                    if node.func.attr == "register":
                        for b in BTN_RE.findall(seg):
                            btn_used[b].append(f"{rel}:{node.lineno}")

    print("\n=== /start handlerlari (faqat BITTA bo'lishi kerak) ===")
    for h in start_handlers or ["(yo'q)"]:
        print("  ", h)
    if len(start_handlers) != 1:
        errors += 1

    print("\n=== poll_answer handlerlari (faqat BITTA, routerda) ===")
    for h in poll_handlers or ["(yo'q)"]:
        print("  ", h)
    if len(poll_handlers) != 1:
        errors += 1

    print("\n=== include_router tartibi ===")
    for r in routers or ["(yo'q)"]:
        print("  ", r)

    print("\n=== Tugmalar ===")
    dead = sorted(b for b in btn_defined if b not in btn_used)
    for b in dead:
        print(f"  ⚠️ JAVOBSIZ tugma: {b}")
    for b, locs in sorted(btn_used.items()):
        if len(locs) > 1:
            print(f"  ⚠️ {b} bir nechta handlerda: {locs}")
    errors += len(dead)

    print("\nNatija:", "✅ muammo yo'q" if errors == 0 else f"❌ {errors} ta muammo")
    return 1 if errors else 0

if __name__ == "__main__":
    sys.exit(main())

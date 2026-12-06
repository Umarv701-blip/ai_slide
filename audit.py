import ast, importlib, py_compile, sys, traceback
from pathlib import Path

ROOT = Path(__file__).parent
SKIP = {"venv", ".venv", "__pycache__", ".git"}
sys.path.insert(0, str(ROOT))
files = [p for p in ROOT.rglob("*.py")
         if not (set(p.parts) & SKIP) and p.name != Path(__file__).name]

print("== 1) py_compile ==")
bad = 0
for p in files:
    try:
        py_compile.compile(str(p), doraise=True)
    except py_compile.PyCompileError as e:
        bad += 1; print("XATO:", p.relative_to(ROOT), e.msg)

print("\n== 2) import testi ==")
for p in files:
    if p.name in ("bot.py", "main.py"):
        continue
    mod = ".".join(p.relative_to(ROOT).with_suffix("").parts)
    mod = mod.removesuffix(".__init__")
    try:
        importlib.import_module(mod)
    except Exception:
        bad += 1
        print("IMPORT XATO:", mod); print(traceback.format_exc(limit=2))

print("\n== 3) signature mosligi ==")
defs = {}
trees = {}
for p in files:
    try:
        trees[p] = ast.parse(p.read_text(encoding="utf-8"))
    except Exception:
        continue
    for n in ast.walk(trees[p]):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = n.args
            pos = [x.arg for x in a.posonlyargs + a.args]
            req = pos[:len(pos) - len(a.defaults)]
            kwonly_req = [x.arg for x, d in zip(a.kwonlyargs, a.kw_defaults) if d is None]
            defs.setdefault(n.name, []).append(
                (p, pos, req, kwonly_req, bool(a.vararg), bool(a.kwarg)))

for p, tree in trees.items():
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        name = n.func.id if isinstance(n.func, ast.Name) else \
               n.func.attr if isinstance(n.func, ast.Attribute) else None
        if name not in defs or len(defs[name]) != 1:
            continue
        dp, pos, req, kreq, va, kw = defs[name][0]
        if any(isinstance(a, ast.Starred) for a in n.args) or \
           any(k.arg is None for k in n.keywords):
            continue
        given = set(pos[:len(n.args)]) | {k.arg for k in n.keywords if k.arg}
        missing = [r for r in req + kreq if r not in given]
        unknown = [k.arg for k in n.keywords if k.arg and not kw and k.arg not in pos
                   and k.arg not in kreq]
        too_many = len(n.args) > len(pos) and not va
        if missing or unknown or too_many:
            bad += 1
            print(f"{p.relative_to(ROOT)}:{n.lineno}  {name}()  "
                  f"yetishmaydi={missing} ortiqcha={unknown} "
                  f"{'ko‘p pozitsion' if too_many else ''}  (def: {dp.relative_to(ROOT)})")

print("\nJAMI MUAMMO:", bad)

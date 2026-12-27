"""No-site source contract checks. Native Frappe targets require Runtime UAT."""
import ast
import json
import re
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def resolve(path):
    parts = path.split(".")
    module = ROOT.joinpath(*parts[:-1]).with_suffix(".py")
    if not module.exists():
        module = ROOT.joinpath(*parts[:-1], "__init__.py")
    if not module.exists():
        return False
    tree = ast.parse(module.read_text(encoding="utf-8"))
    names = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update(a.asname or a.name.split(".")[-1] for a in node.names)
        if isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
    return parts[-1] in names

def nested_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for value in obj.values():
            yield from nested_strings(value)
    elif isinstance(obj, (list, tuple)):
        for value in obj:
            yield from nested_strings(value)

def audit():
    issues = []
    counts = {"python": 0, "json": 0, "doctype": 0, "fields": 0, "hook_targets": 0, "literal_rpc_targets": 0}
    for path in (ROOT / "qorg").rglob("*"):
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"))
            counts["python"] += 1
        elif path.suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            counts["json"] += 1
            if isinstance(data, dict) and data.get("doctype") == "DocType":
                counts["doctype"] += 1
                counts["fields"] += len(data.get("fields", []))
        elif path.suffix == ".js" and path.stat().st_size < 400000:
            for rpc in re.findall(r"""\bmethod\s*:\s*["'](qorg(?:\.[a-zA-Z_]\w*){3,})["']""", path.read_text(encoding="utf-8")):
                counts["literal_rpc_targets"] += 1
                if not resolve(rpc):
                    issues.append(f"{path.relative_to(ROOT)}: {rpc}")
    hooks = runpy.run_path(str(ROOT / "qorg/hooks.py"))
    for key in ("doc_events", "scheduler_events", "after_install", "after_migrate", "before_install", "before_migrate", "permission_query_conditions", "has_permission", "override_whitelisted_methods", "override_doctype_class", "extend_doctype_class"):
        for target in nested_strings(hooks.get(key)):
            if target.startswith("qorg.") and not target.endswith((".js", ".css")):
                counts["hook_targets"] += 1
                if not resolve(target):
                    issues.append(f"{key}: {target}")
    return counts, issues

if __name__ == "__main__":
    counts, issues = audit()
    print(json.dumps({"counts": counts, "unresolved": issues}, indent=2))
    raise SystemExit(bool(issues))

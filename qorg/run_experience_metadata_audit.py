from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCTYPE_ROOT = ROOT / "qorg" / "doctype"


def audit() -> list[str]:
    issues: list[str] = []
    doctypes = {}
    for path in sorted(DOCTYPE_ROOT.glob("experience_*/*.json")):
        data = json.loads(path.read_text())
        doctypes[data["name"]] = (path, data)
        fields = data.get("fields") or []
        names = [row.get("fieldname") for row in fields]
        order = data.get("field_order") or []
        if names != order:
            issues.append(f"{data['name']}: fields and field_order differ")
        if len(names) != len(set(names)):
            issues.append(f"{data['name']}: duplicate fieldname")
        if data.get("istable"):
            controller = path.with_suffix(".py")
            if not controller.exists():
                issues.append(f"{data['name']}: missing Python controller")
            if data.get("permissions"):
                issues.append(f"{data['name']}: child tables must not define standalone permissions")
            visible_width = sum(int(row.get("columns") or 0) for row in fields if row.get("in_list_view"))
            if visible_width > 8:
                issues.append(f"{data['name']}: visible Grid columns total {visible_width}, maximum is 8")
        field_map = {row.get("fieldname"): row for row in fields}
        for index, fieldname in enumerate(order):
            row = field_map.get(fieldname) or {}
            if row.get("fieldtype") == "Table" and (index == 0 or field_map.get(order[index - 1], {}).get("fieldtype") != "Section Break"):
                issues.append(f"{data['name']}.{fieldname}: Table must be preceded by an independent Section Break")
        for row in fields:
            if row.get("fieldtype") == "Table" and not row.get("options"):
                issues.append(f"{data['name']}.{row.get('fieldname')}: Table options missing")
            if row.get("fieldtype") == "Link" and not row.get("options"):
                issues.append(f"{data['name']}.{row.get('fieldname')}: Link options missing")
    for name,(path,data) in doctypes.items():
        for row in data.get("fields") or []:
            if row.get("fieldtype") == "Table" and row.get("options") not in doctypes:
                issues.append(f"{name}.{row.get('fieldname')}: unknown child DocType {row.get('options')}")
    return issues


def run():
    issues = audit()
    print(json.dumps({"ok": not issues, "issues": issues}, indent=2))
    return 0 if not issues else 1


if __name__ == "__main__":
    raise SystemExit(run())

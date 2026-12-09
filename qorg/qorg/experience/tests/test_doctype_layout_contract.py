import json
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[3]
DOCTYPE_ROOT = APP_ROOT / "qorg" / "doctype"
LAYOUT_TYPES = {"Section Break", "Column Break", "Tab Break", "HTML", "Heading"}


def _doctypes():
    for path in sorted(DOCTYPE_ROOT.glob("*/*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("doctype") == "DocType":
            yield path, data


def test_every_child_doctype_has_python_controller_file():
    missing = []
    for path, data in _doctypes():
        if data.get("istable") and not path.with_suffix(".py").exists():
            missing.append(data.get("name"))
    assert missing == []


def test_child_grid_has_at_most_eight_visible_columns():
    violations = []
    for _path, data in _doctypes():
        if not data.get("istable"):
            continue
        visible = [
            field.get("fieldname")
            for field in data.get("fields", [])
            if field.get("in_list_view") and field.get("fieldtype") not in LAYOUT_TYPES
        ]
        if len(visible) > 8:
            violations.append((data.get("name"), visible))
    assert violations == []


def test_field_order_matches_fields_without_duplicates():
    violations = []
    for _path, data in _doctypes():
        fields = [f.get("fieldname") for f in data.get("fields", []) if f.get("fieldname")]
        order = data.get("field_order", [])
        if len(fields) != len(set(fields)) or len(order) != len(set(order)) or set(fields) != set(order):
            violations.append(data.get("name"))
    assert violations == []

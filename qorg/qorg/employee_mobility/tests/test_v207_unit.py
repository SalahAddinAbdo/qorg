import ast,json
from pathlib import Path
ROOT=Path(__file__).parents[3]

def test_patch_registered_once():
    patches=(ROOT.parent/"patches.txt").read_text().splitlines();name="qorg.qorg.patches.v2_0.employee_mobility"
    assert patches.count(name)==1

def test_migration_is_non_destructive():
    text=(ROOT/"qorg/employee_mobility/migration.py").read_text()
    assert "inventory-only; no automatic deletion" in text
    assert "delete_doc" not in text and "drop table" not in text.lower()

def test_rollback_disables_not_deletes():
    text=(ROOT/"qorg/employee_mobility/rollback.py").read_text()
    assert "is_active" in text and "enabled" in text
    assert "delete_doc" not in text

def test_json_field_orders_and_standard_ownership():
    for path in (ROOT/"qorg/doctype").glob("*/*.json"):
        data=json.loads(path.read_text());fields=[x["fieldname"] for x in data.get("fields",[])]
        assert data.get("field_order",[])==fields,(data.get("name"),"field_order")
        assert len(fields)==len(set(fields)),(data.get("name"),"duplicates")
        assert data.get("custom",0)==0,(data.get("name"),"custom")

def test_acceptance_modules_parse():
    for name in ("migration.py","acceptance.py","rollback.py"):
        ast.parse((ROOT/"qorg/employee_mobility"/name).read_text())

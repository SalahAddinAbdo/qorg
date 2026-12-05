import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_repair_patch_compares_check_defaults_type_safely():
    source = (
        ROOT / "patches/v6_4/reconcile_company_settings.py"
    ).read_text()
    ast.parse(source)
    assert "cint(current) == cint(default)" in source
    assert "_is_replaceable_default(current, df)" in source


def test_repair_patch_reuses_legacy_normalization():
    source = (
        ROOT / "patches/v6_4/reconcile_company_settings.py"
    ).read_text()
    assert "normalize_legacy_value(" in source
    assert "FIELD_MAP" in source

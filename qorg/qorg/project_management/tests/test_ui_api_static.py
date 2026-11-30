from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def test_paged_ui_api_has_stable_keys_and_supported_page_lengths():
    source = (ROOT / "qorg/qorg/project_management/ui_api.py").read_text()
    assert "MAX_PAGE_SIZE = 500" in source
    assert "PAGE_SIZES = {10, 20, 50, 100, 500}" in source
    assert source.count('row["_row_key"]') >= 3
    assert 'section == "budget_periods"' in source
    assert 'row["name"] = row.get("budget_period")' in source


def test_rebuilt_lists_use_api_row_keys():
    for relative in (
        "islands/src/project_finance/Root.vue",
        "islands/src/document_cycles/Root.vue",
        "islands/src/employee_workload/Root.vue",
    ):
        source = (ROOT / relative).read_text()
        assert 'row-key="_row_key"' in source

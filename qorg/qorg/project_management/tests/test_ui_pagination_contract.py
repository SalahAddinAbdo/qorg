from pathlib import Path
import json
ROOT = Path(__file__).resolve().parents[4]
CONTRACT = json.loads((ROOT / "qorg/qorg/project_management/contracts/frappe_ui_v16.json").read_text())


def test_shared_pagination_state_matches_list_footer_contract():
    pagination = (ROOT / "islands/src/shared/pagination.js").read_text()
    footer = (ROOT / "islands/src/shared/StandardListFooter.vue").read_text()
    for name in ("totalCount", "totalCapped", "hasNextPage", "hasCounts", "pageSize"):
        assert name in pagination
    for prop in ("total-count", "total-capped", "has-next-page", "has-counts", "page-size"):
        assert prop in footer
    assert "[20, 100, 500]" in pagination


def test_current_ui_api_limits_are_recorded_as_migration_debt():
    source = (ROOT / "qorg/qorg/project_management/complete_api.py").read_text()
    assert "limit=5000" in source
    assert CONTRACT["maximum_ui_page_length"] == 500

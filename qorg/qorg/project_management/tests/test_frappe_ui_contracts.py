from __future__ import annotations
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CONTRACT = json.loads((ROOT / "qorg/qorg/project_management/contracts/frappe_ui_v16.json").read_text())


def _apps_root():
    for parent in ROOT.parents:
        if parent.name == "apps":
            return parent
    return ROOT.parent


def test_project_embedded_list_contract_when_erpnext_source_is_available():
    source = _apps_root() / CONTRACT["embedded_project_tasks"]["relative_path"]
    if not source.exists():
        return
    text = source.read_text()
    missing = [marker for marker in CONTRACT["embedded_project_tasks"]["markers"] if marker not in text]
    assert not missing, f"ERPNext Project task-list contract changed; missing: {missing}"


def test_shared_components_use_the_standard_frappe_primitives():
    shared = ROOT / "islands/src/shared"
    standard_list = (shared / "StandardList.vue").read_text()
    footer = (shared / "StandardListFooter.vue").read_text()
    tabs = (shared / "ViewTabs.vue").read_text()
    kpis = (shared / "KpiCards.vue").read_text()
    assert 'from "frappe-ui/list"' in standard_list
    for name in ("List", "ListHeader", "ListHeaderCell", "ListRow", "ListCell"):
        assert name in standard_list
    assert '@framework/ui/experimental/List' in footer
    assert "TabButtons" in tabs and 'variant="solid"' not in tabs
    assert "NumberCard" in kpis


def test_shared_components_inherit_theme_tokens_and_do_not_embed_colors():
    source = "\n".join(path.read_text() for path in (ROOT / "islands/src/shared").glob("*.vue"))
    for token in CONTRACT["standard_tokens"]:
        assert token in source
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", source)
    assert "rgb(" not in source.lower()
    assert "rgba(" not in source.lower()


def test_existing_manual_table_debt_cannot_increase_before_migration():
    limits = CONTRACT["legacy_debt_limits"]
    roots = {
        "project_finance_tables": ROOT / "islands/src/project_finance/Root.vue",
        "document_cycles_tables": ROOT / "islands/src/document_cycles/Root.vue",
        "employee_workload_tables": ROOT / "islands/src/employee_workload/Root.vue",
    }
    for key, path in roots.items():
        assert path.read_text().count("<table") <= limits[key]
    solid_count = sum(path.read_text().count("?'solid'") + path.read_text().count('?\"solid\"') for path in roots.values())
    assert solid_count <= limits["solid_tab_buttons_total"]


def test_overview_consumes_the_shared_header_and_kpi_components():
    source = (ROOT / "islands/src/project_overview/Root.vue").read_text()
    assert "IslandHeader" in source
    assert "KpiCards" in source
    assert "NumberCard" not in source

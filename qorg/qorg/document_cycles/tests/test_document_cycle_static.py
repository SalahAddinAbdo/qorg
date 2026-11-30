from pathlib import Path

ROOT = Path(__file__).parents[1]


def text(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_registry_covers_standard_and_qorg_procurement_documents():
    source = text("registry.py")
    for doctype in (
        "Material Request", "Request for Quotation", "Supplier Quotation", "Purchase Order",
        "Purchase Receipt", "Purchase Invoice", "Payment Entry", "Procurement Process",
        "Procurement Submission", "Procurement Bid Opening", "Bid Precheck", "Procurement Clarification",
        "Award Decision", "Framework Agreement", "Framework Call Off", "Procure Acceptance",
        "Work Commencement Notice", "Stock Handover", "Commitment Ledger",
    ):
        assert f'"{doctype}"' in source


def test_graph_is_permission_filtered_and_row_relationship_aware():
    source = text("engine.py")
    assert "can_read_doctype" in source
    assert "can_read_document" in source
    assert "CHILD_RELATIONS" in source
    assert "Payment Entry Reference" in text("registry.py")
    assert "frappe.db.sql" not in source


def test_api_requires_project_permission_and_is_read_only():
    source = text("api.py") + text("engine.py")
    assert 'frappe.has_permission("Project", "read", project)' in source
    assert "@frappe.whitelist()" in source
    assert ".save(" not in source and ".insert(" not in source and "delete_doc" not in source


def test_findings_cover_operational_breaks():
    source = text("findings.py")
    for code in ("OVERDUE", "BLOCKED_OR_REJECTED", "ORDER_WITHOUT_FULFILMENT", "STANDALONE_INVOICE"):
        assert code in source


def test_registered_cycles_cover_budget_contracts_and_assets():
    source = text("registry.py")
    for cycle in ("Budget Control", "Contracts", "Inventory and Assets", "Project Delivery", "Workforce and Effort"):
        assert f'"{cycle}"' in source
    engine = text("engine.py")
    assert "build_registered_cycle" in engine


def test_cycle_names_are_server_driven():
    api = text("api.py")
    registry = text("registry.py")
    assert "get_available_project_cycles" in api
    assert "available_cycle_names" in registry


def test_workforce_cycle_uses_child_table_project_seeds():
    registry = text("registry.py")
    engine = text("engine.py")
    assert '"Workforce Funding Destination", "project"' in registry
    assert '"Timesheet Detail", "project"' in registry
    assert 'cycle_spec.get("child_seeds"' in engine
    assert 'can_read_document(parent_dt, parent)' in engine


def test_child_tables_never_use_permission_checked_get_list():
    engine = text("engine.py")
    assert 'frappe.get_list(child,' not in engine
    assert 'frappe.get_all(child,' in engine
    assert 'can_read_document(parent, name)' in engine

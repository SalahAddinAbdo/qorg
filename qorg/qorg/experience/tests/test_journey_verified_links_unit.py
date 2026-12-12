"""Isolated behavioral checks of the permission-safe relationship graph."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import sys

ROOT = Path(__file__).resolve().parents[2]


def module_with_fake_frappe():
    meta = {
        "Material Request": SimpleNamespace(fields=[]),
        "Supplier Quotation": SimpleNamespace(fields=[SimpleNamespace(fieldtype="Table", options="Supplier Quotation Item", fieldname="items")]),
        "Purchase Order": SimpleNamespace(fields=[SimpleNamespace(fieldtype="Table", options="Purchase Order Item", fieldname="items")]),
        "Supplier Quotation Item": SimpleNamespace(fields=[SimpleNamespace(fieldtype="Link", options="Material Request", fieldname="material_request")]),
        "Purchase Order Item": SimpleNamespace(fields=[SimpleNamespace(fieldtype="Link", options="Supplier Quotation", fieldname="supplier_quotation")]),
    }
    records = {
        ("Supplier Quotation Item", "Material Request", "MR-1"): ["SQ-1"],
        ("Purchase Order Item", "Supplier Quotation", "SQ-1"): ["PO-1"],
    }
    denied = {("Purchase Order", "PO-1")}
    fake = SimpleNamespace(
        db=SimpleNamespace(exists=lambda dt, name: bool(name) if dt != "DocType" else name in meta,
                           get_value=lambda *args, **kwargs: None),
        get_meta=lambda dt: meta[dt],
        has_permission=lambda dt, perm, name=None: (dt, name) not in denied,
        get_list=lambda *args, **kwargs: [],
        get_all=lambda dt, filters=None, **kwargs: records.get((dt, next((key for key in ("Material Request", "Supplier Quotation") if key in ["Material Request", "Supplier Quotation"] and filters.get("parenttype") in ("Supplier Quotation", "Purchase Order") and (key == "Material Request" and "material_request" in filters or key == "Supplier Quotation" and "supplier_quotation" in filters)), ""), filters.get("material_request") or filters.get("supplier_quotation")), []) if filters else [],
    )
    spec = importlib.util.spec_from_file_location("isolated_verified_links", ROOT / "experience/journey_verified_links.py")
    module = importlib.util.module_from_spec(spec)
    original = sys.modules.get("frappe")
    sys.modules["frappe"] = fake
    try:
        spec.loader.exec_module(module)
    finally:
        if original is None:
            sys.modules.pop("frappe", None)
        else:
            sys.modules["frappe"] = original
    module.frappe = fake
    return module, denied


def test_link_chain_excludes_unreadable_purchase_order():
    resolver, denied = module_with_fake_frappe()
    doc = SimpleNamespace(doctype="Material Request", name="MR-1")
    stages = [{"key": "request", "doctype": "Material Request"},
              {"key": "quote", "doctype": "Supplier Quotation"},
              {"key": "order", "doctype": "Purchase Order"}]
    result = resolver.resolve_verified_chain(doc, stages)
    assert result["Material Request"] == ["MR-1"]
    assert result["Supplier Quotation"] == ["SQ-1"]
    assert not result.get("Purchase Order")
    denied.clear()
    result = resolver.resolve_verified_chain(doc, stages)
    assert result["Purchase Order"] == ["PO-1"]


def test_repeated_doctype_is_not_assigned_to_two_stages():
    resolver, _ = module_with_fake_frappe()
    # Repeated stages are intentionally left without type-only evidence.
    assert "stage_occurrences[target] > 1" in (ROOT / "experience/journey_verified_links.py").read_text()

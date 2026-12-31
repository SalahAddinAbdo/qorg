"""Regression cases for the two merged native material-request forms."""
import importlib.util
from pathlib import Path
import sys
from types import ModuleType

import unittest
from unittest.mock import patch


def load_layout():
    fake = ModuleType("frappe")
    path = Path(__file__).with_name("material_request_layout.py")
    if not path.exists():
        path = Path(__file__).resolve().parents[1] / "material_request_layout.py"
    spec = importlib.util.spec_from_file_location("mr_layout_test_subject", path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"frappe": fake}):
        spec.loader.exec_module(module)
    return module


def sections(order):
    """Fixture names for standard and custom layout breaks."""
    result = {}
    current = "__first"
    result[current] = [[]]
    sections = {
        "type_section", "warehouse_section", "items_section", "terms_tab",
        "terms_section_break", "more_info_tab", "connections_tab",
        "route_planning_section", "procurement_planning_tab", "issue_context_section",
        "custom_requested_by", "rate_and_amount_section_break", "quantity_and_warehouse",
        "accounting_details_section", "qorg_estimate_section", "qorg_specification_section",
        "qorg_delivery_section", "qorg_procurement_section", "qorg_procurement_requirements_section",
        "qorg_procurement_exception_section",
    }
    columns = {
        "column_break_2", "column_break5", "route_planning_column", "issue_context_column",
        "custom_column_break_gk96f", "col_break2", "col_break3", "qorg_estimate_column_2",
        "qorg_estimate_column_3", "qorg_delivery_column_2", "qorg_procurement_policy_column_2",
        "qorg_procurement_requirements_column_2", "qorg_procurement_requirements_column_3",
    }
    for name in order:
        if name in sections:
            current = name
            result[current] = [[]]
        elif name in columns:
            result[current].append([])
        else:
            result[current][-1].append(name)
    return result


class TestMaterialRequestLayout(unittest.TestCase):
    def test_request_legacy_order_and_balanced_sections(self):
        layout = load_layout()
        original = [
            "type_section", "naming_series", "material_request_type", "company", "column_break_2",
            "transaction_date", "schedule_date", "amended_from",
            *[name for name in layout.PROCUREMENT_FIELDS if name != "route_planning_section"],
            "issue_context_section", *layout.ISSUE_FIELDS, "warehouse_section", "scan_barcode",
            "set_from_warehouse", "column_break5", "set_warehouse", "items_section", "items",
            "custom_requested_by", "custom_requested_by1", "custom_column_break_gk96f",
            "custom_date", "custom_designation", "terms_tab", "terms_section_break", "terms",
            "procurement_planning_tab", "route_planning_section", "more_info_tab",
            "local_unmanaged_field", "connections_tab",
        ]
        desired = layout.planned_order(layout.REQUEST, original)
        assert set(desired) == set(original)
        assert len(desired) == len(original)
        assert layout.planned_order(layout.REQUEST, desired) == desired
        grouped = sections(desired)
        for section, counts in {
            "qorg_procurement_section": [4, 5],
            "route_planning_section": [2, 3],
            "qorg_procurement_requirements_section": [3, 3, 3],
            "qorg_procurement_exception_section": [2],
            "issue_context_section": [5, 5],
            "custom_requested_by": [2, 1],
        }.items():
            assert [len(col) for col in grouped[section]] == counts
        assert grouped["items_section"] == [["items"]]
        assert desired.index("route_planning_section") < desired.index("terms_tab")
        assert desired.index("more_info_tab") < desired.index("local_unmanaged_field")


    def test_item_native_rate_and_delivery_are_not_mixed(self):
        layout = load_layout()
        original = [
            "item_code", "item_name", "quantity_and_warehouse", "qty", "stock_uom",
            "from_warehouse", "warehouse", "col_break2", "uom", "conversion_factor", "stock_qty",
            "rate_and_amount_section_break", "rate", *layout.ITEM_ESTIMATE_FIELDS,
            "price_list_rate", "col_break3", "amount", "accounting_details_section",
            "expense_account", "local_unmanaged_field",
        ]
        desired = layout.planned_order(layout.ITEM, original)
        assert set(desired) == set(original)
        assert len(desired) == len(original)
        assert layout.planned_order(layout.ITEM, desired) == desired
        grouped = sections(desired)
        assert grouped["quantity_and_warehouse"] == [
            ["qty", "uom", "conversion_factor"],
            ["warehouse", "from_warehouse", "stock_uom", "stock_qty"],
        ]
        assert grouped["rate_and_amount_section_break"] == [["rate", "price_list_rate"], ["amount"]]
        assert [len(col) for col in grouped["qorg_estimate_section"]] == [2, 2, 2]
        assert grouped["qorg_specification_section"] == [["custom_required_specification"]]
        assert grouped["qorg_delivery_section"] == [
            ["custom_required_delivery_location"], ["custom_required_delivery_date"],
        ]
        assert grouped["accounting_details_section"] == [["expense_account", "local_unmanaged_field"]]


    def test_optional_fields_and_unknown_layout_are_preserved(self):
        layout = load_layout()
        for doctype in (layout.REQUEST, layout.ITEM):
            original = ["local_first", "item_code", "custom_procurement_type", "local_last"]
            assert layout.planned_order(doctype, original) == original
        assert all(key in {
            "qorg_procurement_column_2", "qorg_procurement_column_3",
            "custom_column_break_j7xuw",
        } for key in layout.OBSOLETE_REQUEST_COLUMNS)


    def test_property_setter_is_idempotent_and_only_updates_order(self):
        layout = load_layout()
        calls = []
        desired = ["item_code", "qty"]
        class DB:
            value = None
            def get_value(self, *_args):
                return self.value
            def exists(self, *_args):
                return self.value is not None
            def set_value(self, *_args, **_kwargs):
                self.value = _args[3]
                calls.append("update")
        db = DB()
        layout.frappe.db = db
        def make_property_setter(args, **kwargs):
            assert args["doctype_or_field"] == "DocType"
            assert args["property"] == "field_order"
            db.value = args["value"]
            calls.append("insert")
        layout.frappe.make_property_setter = make_property_setter
        layout.frappe.clear_cache = lambda **kwargs: calls.append("clear")
        assert layout._set_field_order(layout.ITEM, desired)
        assert not layout._set_field_order(layout.ITEM, desired)
        assert layout._set_field_order(layout.ITEM, list(reversed(desired)))
        assert calls == ["insert", "clear", "update", "clear"]


    def test_legacy_removal_checks_type_and_reanchors_dependents(self):
        layout = load_layout()
        calls = []
        class DB:
            def get_value(self, _dt, name, _field):
                # The first legacy record is a layout-only column. A record of
                # any other type must never be removed, even with the same name.
                return "Column Break" if name.endswith("qorg_procurement_column_2") else "Data"
            def set_value(self, *args, **kwargs):
                calls.append(("update", args, kwargs))
        class Meta:
            def has_field(self, _name):
                return True
        layout.frappe.db = DB()
        layout.frappe.get_meta = lambda *a, **kw: Meta()
        layout.frappe.get_all = lambda *a, **kw: ["Material Request-local_field"]
        layout.frappe.delete_doc = lambda *a, **kw: calls.append(("delete", a, kw))
        layout.frappe.clear_cache = lambda **kw: None
        assert layout._remove_obsolete_columns() == ["qorg_procurement_column_2"]
        assert calls[0][1] == ("Custom Field", "Material Request-local_field",
                                "insert_after", "qorg_procurement_policy_column_2")
        assert calls[1][1] == ("Custom Field", "Material Request-qorg_procurement_column_2")


if __name__ == "__main__":
    unittest.main()

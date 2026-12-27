"""Focused no-site checks for cross-document lifecycle repairs."""
import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_remediation import APP, Record, fake_frappe, load
from qorg.tests.test_qorg143_closeout_remediation import module
from qorg.qorg.employee_lifecycle.separation_clearance.amounts import outstanding_by_currency

BASE = "qorg.qorg."


class IntegrationContractTests(unittest.TestCase):
    def setUp(self):
        self.f, utils = fake_frappe()
        self.f._ = lambda value: value
        self.f.throw = Mock(side_effect=ValueError)
        self.f.PermissionError = PermissionError
        self.f._dict = Record
        self.f.get_doc = Mock()
        self.f.get_meta = Mock(return_value=SimpleNamespace(has_field=lambda field: True))
        self.f.get_list = Mock(return_value=[])
        self.f.get_all = Mock(return_value=[])
        self.f.session = SimpleNamespace(user="test")
        utils.now_datetime = lambda: "2026-12-27"
        self.patcher = patch.dict(sys.modules, {"frappe": self.f, "frappe.utils": utils,
                    "frappe.model.document": module("frappe.model.document", Document=object)})
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_clearance_currency_breakdown(self):
        amounts = outstanding_by_currency([Record(currency="USD",outstanding_amount="12.25"),Record(currency="YER",outstanding_amount=1000)])
        self.assertEqual(amounts["by_currency"],{"USD":"12.25","YER":"1000"})
        self.assertIsNone(amounts["total"])
        self.assertTrue(amounts["has_outstanding"])

    def test_clearance_missing_currency_not_zero_or_combined(self):
        amounts = outstanding_by_currency([Record(outstanding_amount=50),Record(currency="USD",outstanding_amount=75)])
        self.assertEqual(amounts["missing_currency"],1)
        self.assertIsNone(amounts["total"])
        self.assertTrue(amounts["has_outstanding"])

    def test_clearance_single_currency_decimal_totals(self):
        amounts = outstanding_by_currency([Record(currency="USD",outstanding_amount=.1),Record(currency="USD",outstanding_amount=.2)])
        self.assertEqual(amounts["total"],.3)
        self.assertEqual(amounts["currency"],"USD")

    def test_clearance_nonzero_items_even_when_net_zero(self):
        amounts = outstanding_by_currency([Record(currency="USD",outstanding_amount=20),Record(currency="USD",outstanding_amount=-20)])
        self.assertEqual(amounts["total"],0)
        self.assertTrue(amounts["has_outstanding"])

    def test_specialized_report_server_type_and_currency(self):
        security = module(BASE+"enterprise_foundation.report_security",require_company=Mock(),visible_companies=lambda *a:["COMP"],parent_condition=lambda *a:"1=1",append_parent_scope=Mock())
        sys.modules[security.__name__]=security
        report = load(BASE+"service_allowance.register_report","service_allowance/register_report.py")
        self.f.db.sql.return_value=[]
        report.execute_register({"accrual_type":"Other","currency":"USD","project":"P","funding_agreement":"G"},fixed_type="Daily Worker Wages")
        query, binds = self.f.db.sql.call_args.args
        self.assertEqual(binds["accrual_type"],"Daily Worker Wages")
        self.assertEqual(binds["currency"],"USD")
        self.assertIn("d.project=%(project)s and d.funding_agreement=%(funding_agreement)s",query)
        self.assertIn("scoped_allocated_amount",query)

    def test_stock_handover_rejects_foreign_or_missing_source_row(self):
        svc = load(BASE+"inventory_asset_custody.handover_service","inventory_asset_custody/handover_service.py")
        source=Record(docstatus=1,purpose="Material Issue",company="C")
        source.items=[Record(name="ROW-1",item_code="ITEM",uom="Nos",qty=10,basic_rate=4)]
        source.check_permission=Mock()
        self.f.get_doc.return_value=source
        doc=Record(stock_entry="SE",company="C")
        doc.items=[Record(stock_entry_detail="OTHER",item_code="ITEM",uom="Nos",issued_qty=10)]
        with self.assertRaises(ValueError):svc.validate_source_stock_entry(doc)
        doc.items=[Record(stock_entry_detail="ROW-1",item_code="ITEM",uom="Nos",issued_qty=9)]
        with self.assertRaises(ValueError):svc.validate_source_stock_entry(doc)
        doc.items=[Record(stock_entry_detail="ROW-1",item_code="ITEM",uom="Nos",issued_qty=10)]
        svc.validate_source_stock_entry(doc)
        self.assertEqual(doc.items[0].unit_cost if hasattr(doc.items[0],"unit_cost") else doc.items[0].get("unit_cost"),4)

    def test_handover_cancel_does_not_clear_another_link(self):
        svc=load(BASE+"inventory_asset_custody.handover_service","inventory_asset_custody/handover_service.py")
        self.f.db.get_value.side_effect=["SE","SH-OTHER"]
        svc.sync_handover_link(Record(name="SH",stock_entry="SE"),False)
        self.f.db.set_value.assert_not_called()

    def test_legacy_orphan_table_blocks_acceptance(self):
        migration=load(BASE+"cost_distribution.service_allowance_migration","cost_distribution/service_allowance_migration.py")
        self.f.db.exists.side_effect=lambda dt,name: name in (migration.NEW_MAIN,migration.NEW_LINE)
        self.f.db.table_exists.side_effect=lambda dt:dt==migration.OLD_MAIN
        self.f.db.sql.return_value=[(7,)]
        self.assertIn("7 legacy rows",migration.inspect_legacy_schema()[0])

    def test_fresh_schema_without_legacy_is_not_an_error(self):
        migration=load(BASE+"cost_distribution.service_allowance_migration","cost_distribution/service_allowance_migration.py")
        self.f.db.exists.side_effect=lambda dt,name:name in (migration.NEW_MAIN,migration.NEW_LINE)
        self.f.db.table_exists.return_value=False
        self.assertEqual(migration.inspect_legacy_schema(),[])

    def test_asset_return_requires_matching_asset(self):
        svc=load(BASE+"inventory_asset_custody.custody_lifecycle","inventory_asset_custody/custody_lifecycle.py")
        self.f.get_doc.return_value=Record(docstatus=1,company="C",asset_movement="ISSUE",asset="A",custodian="EMP")
        movement=Record(purpose="Receipt",custom_asset_custody="CUST",custom_return_against_movement="ISSUE",company="C",assets=[Record(asset="OTHER",from_employee="EMP")])
        with self.assertRaises(ValueError):svc._return_custody(movement)

    def test_custody_return_field_is_native_read_only_reference(self):
        data=json.loads((APP/"doctype/asset_custody/asset_custody.json").read_text())
        field=next(f for f in data["fields"] if f["fieldname"]=="return_movement")
        self.assertEqual((field["options"],field["read_only"],field["no_copy"]),("Asset Movement",1,1))

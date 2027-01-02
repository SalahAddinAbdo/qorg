"""Source regression coverage for Material Request estimate conversion."""
from html import escape
import sys
import unittest
from types import ModuleType
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_remediation import fake_frappe, load, Record


class Row(Record):
    def __setattr__(self, key, value):
        self[key] = value


class EstimateCurrencyTests(unittest.TestCase):
    def setUp(self):
        self.fr, self.utils = fake_frappe()
        self.fr._ = lambda value: value
        self.fr.throw = Mock(side_effect=ValueError)
        self.fr.get_cached_value = Mock(return_value="USD")
        self.fr._dict = Row
        self.fr.db.get_value.return_value = Row()
        native = ModuleType("erpnext.setup.utils")
        self.fx = native.get_exchange_rate = Mock(side_effect=lambda source, target, date, args: {"EUR": 1.2, "SAR": 0.25}.get(source, 0))
        self.ctx = patch.dict(sys.modules, {"frappe": self.fr, "frappe.utils": self.utils, "erpnext.setup.utils": native})
        self.ctx.start()
        self.addCleanup(self.ctx.stop)
        self.est = load("qorg.qorg.procurement_contracting.estimate_currency", "procurement_contracting/estimate_currency.py")
        self.amt = load("qorg.qorg.finance_period_control.amount_policy", "finance_period_control/amount_policy.py")
        self.doc = Row(doctype="Material Request", company="C", transaction_date="2026-06-01", docstatus=0, items=[])

    def row(self, currency, cost, qty=2, **kw):
        return Row(custom_estimate_currency=currency, custom_estimated_unit_cost=cost, qty=qty, **kw)

    def test_mixed_row_values_are_summed_in_company_currency(self):
        rates = {}
        results = [self.est.request_estimate(self.doc, row, rates=rates) for row in (
            self.row("EUR", 50), self.row("SAR", 200), self.row("USD", 20), self.row("EUR", 25))]
        self.assertAlmostEqual(sum(r["base_amount"] for r in results), 320)
        self.assertEqual(self.fx.call_count, 2)
        self.fx.assert_any_call("EUR", "USD", "2026-06-01", args="for_buying")

    def test_company_currency_does_not_request_fx(self):
        result = self.est.request_estimate(self.doc, self.row("USD", 50, custom_estimate_exchange_rate=99))
        self.assertEqual(result["base_amount"], 100)
        self.fx.assert_not_called()

    def test_server_ignores_client_supplied_rate(self):
        row = self.row("EUR", 50, custom_estimate_exchange_rate=100, custom_estimate_base_currency="USD")
        estimate = self.est.request_estimate(self.doc, row)
        self.est.apply_estimate(row, estimate)
        self.assertEqual((row.custom_estimate_exchange_rate, row.custom_estimated_base_amount), (1.2, 120))

    def test_missing_exchange_rate_fails_closed(self):
        with self.assertRaises(ValueError):
            self.est.request_estimate(self.doc, self.row("JPY", 50))

    def test_missing_rate_is_not_required_for_empty_estimate(self):
        self.assertEqual(self.est.request_estimate(self.doc, self.row("JPY", 0))["base_amount"], 0)
        self.fx.assert_not_called()

    def test_native_unpriced_row_uses_erpnext_rate(self):
        result = self.est.request_estimate(self.doc, Row(qty=2, rate=50))
        self.assertEqual(result["base_amount"], 100)

    def test_prefilled_company_currency_uses_native_rate(self):
        row = self.row("USD", 0, qty=2, rate=556)
        estimate = self.est.request_estimate(self.doc, row)
        self.est.apply_estimate(row, estimate)
        self.assertEqual(row.custom_estimated_base_amount, 1112)
        self.fx.assert_not_called()

    def test_foreign_currency_without_estimate_does_not_mislabel_native_rate(self):
        with self.assertRaises(ValueError):
            self.est.request_estimate(self.doc, self.row("EUR", 0, qty=2, rate=556))
        self.fx.assert_not_called()

    def test_ledger_preserves_source_currency_and_submitted_rate(self):
        row = self.row("EUR", 50, custom_estimate_exchange_rate=1.2, custom_estimate_base_currency="USD",
                       custom_estimated_amount=100, custom_estimated_base_amount=120)
        self.doc.docstatus = 1
        self.fx.side_effect = AssertionError("Submitted snapshot must not fetch a different rate")
        result = self.amt.calculate_row_amount(self.doc, row)
        self.assertEqual((result["transaction_currency"], result["transaction_amount"],
                          result["company_currency"], result["base_amount"], result["conversion_rate"]),
                         ("EUR", 100, "USD", 120, 1.2))

    def test_legacy_submitted_foreign_estimate_uses_transaction_date(self):
        self.doc.docstatus = 1
        result = self.amt.calculate_row_amount(self.doc, self.row("SAR", 200, custom_estimated_amount=400))
        self.assertEqual((result["transaction_currency"], result["base_amount"]), ("SAR", 100))
        self.fx.assert_called_once_with("SAR", "USD", "2026-06-01", args="for_buying")

    def test_draft_commitment_matches_policy_estimate(self):
        row = self.row("EUR", 50, custom_estimated_amount=9999, custom_estimate_exchange_rate=99)
        result = self.amt.calculate_row_amount(self.doc, row)
        estimate = self.est.request_estimate(self.doc, row)
        self.assertEqual(result["base_amount"], estimate["base_amount"])

    def test_bad_rate_cannot_enter_commitment(self):
        self.fx.side_effect = None
        self.fx.return_value = float("nan")
        with self.assertRaises(ValueError):
            self.amt.calculate_row_amount(self.doc, self.row("EUR", 50))

    def test_negative_amount_rejected(self):
        with self.assertRaises(ValueError):
            self.est.request_estimate(self.doc, self.row("EUR", -1))

    def test_actual_procurement_policy_uses_converted_threshold(self):
        pkg = "qorg.qorg.procurement_contracting."
        settings = ModuleType(pkg + "settings")
        settings.get_setting = lambda *args: 1
        effective = ModuleType("qorg.qorg.enterprise_foundation.effective_settings")
        effective.get_company_effective_setting = lambda *args: None
        effective.is_company_setting_enabled = lambda *args, **kwargs: True
        with patch.dict(sys.modules, {pkg+"settings": settings, effective.__name__: effective}):
            mr = load(pkg+"material_request", "procurement_contracting/material_request.py")
            self.doc.material_request_type = "Purchase"
            self.doc.custom_procurement_type = "Goods"
            self.doc.items = [self.row("SAR", 200), self.row("EUR", 50)]
            self.fr.get_all = Mock(return_value=[
                Row(name="LOW", company="C", currency="USD", procurement_type="Goods", minimum_amount=0,
                    maximum_amount=300, procurement_method="DIRECT", priority=0, emergency_only=0),
                Row(name="HIGH", company="C", currency="USD", procurement_type="Goods", minimum_amount=301,
                    maximum_amount=None, procurement_method="TENDER", priority=0, emergency_only=0)])
            self.fr.get_doc = Mock(return_value=Row(docstatus=1, disabled=0, requires_procurement_process=0))
            self.assertTrue(mr.apply_procurement_policy(self.doc))
            self.assertEqual(self.doc.custom_estimated_procurement_value, 220)
            self.assertEqual(self.doc.custom_procurement_method, "DIRECT")
            self.assertEqual(self.doc["items"][0].custom_estimated_base_amount, 100)
            self.doc.custom_procurement_type = "Services"
            self.doc.items = [self.row("USD", 0, qty=2, rate=556)]
            self.utils.escape_html = escape
            self.fr.throw.side_effect = lambda message, **kwargs: (_ for _ in ()).throw(ValueError(message))
            with self.assertRaisesRegex(ValueError, "No active Procurement Policy Rule matches"):
                mr.apply_procurement_policy(self.doc)
            message = self.fr.throw.call_args.args[0]
            for detail in ("1112", "2026-06-01", "Services", "USD"):
                self.assertIn(detail, message)
            self.fr.get_all.return_value = [
                Row(name="SERVICE", company="C", currency="USD", procurement_type="Services", minimum_amount=1000,
                    maximum_amount=2000, procurement_method="DIRECT", priority=0, emergency_only=0)]
            self.assertTrue(mr.apply_procurement_policy(self.doc))
            self.assertEqual(self.doc.custom_estimated_procurement_value, 1112)
            self.assertEqual(self.doc.custom_procurement_policy_rule, "SERVICE")

    def test_preview_cannot_bypass_permissions(self):
        self.fr.whitelist = lambda **kwargs: lambda fn: fn
        self.fr.PermissionError = PermissionError
        self.fr.throw.side_effect = lambda message, exc=ValueError: (_ for _ in ()).throw(exc(message))
        self.fr.has_permission.return_value = False
        preview = load("qorg.qorg.procurement_contracting.estimate_preview", "procurement_contracting/estimate_preview.py")
        with self.assertRaises(PermissionError):
            preview.preview_request_estimates("C", "2026-06-01", "[]")
        self.fx.assert_not_called()

    def test_total_does_not_drift_at_policy_boundary(self):
        self.assertEqual(self.est.total_base_amount([{"base_amount": 0.1}, {"base_amount": 0.2}]), 0.3)


    def test_exchange_rate_custom_field_uses_native_precision_range(self):
        # Native Frappe Custom Field.precision is a Select allowing 0..9.
        # Check provisioning metadata before it reaches the migration hook.
        import ast
        from pathlib import Path
        path = Path(__file__).resolve().parents[1] / "qorg" / "procurement_contracting" / "provisioning.py"
        tree = ast.parse(path.read_text())
        fields = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                try:
                    value = ast.literal_eval(node)
                except (ValueError, TypeError):
                    continue
                if value.get("fieldname") == "custom_estimate_exchange_rate":
                    fields.append(value)
        self.assertEqual(len(fields), 1)
        self.assertIn(str(fields[0]["precision"]), {str(i) for i in range(10)})
        self.assertEqual(fields[0]["fieldtype"], "Float")


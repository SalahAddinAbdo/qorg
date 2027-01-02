"""Source-level regressions for allocation and amendment closure; no site access."""
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch
import sys

from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod
from qorg.tests.test_qorg143_remediation import load


class AllocationClosureTests(Base):
    def setUp(self):
        super().setUp()
        self.u.add_days = lambda d, days: date.fromisoformat(str(d)) + timedelta(days=days)
        self.u.add_months = Mock()
        self.u.nowdate = lambda: "2026-12-27"
        self.u.today = self.u.nowdate
        self.u.flt = lambda v, precision=None: round(float(v or 0), precision) if precision is not None else float(v or 0)
        self.patch = patch.dict(sys.modules, {
            "qorg.qorg.shared_cost_allocation.validation": mod("validation", validate_rule=Mock()),
            "qorg.qorg.enterprise_foundation.effective_settings": mod("settings", get_company_effective_setting=Mock()),
            "frappe.model.document": mod("document", Document=Doc),
        })
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.e = load("qorg.qorg.shared_cost_allocation.engine", "shared_cost_allocation/engine.py")

    def test_recreate_uses_approved_rows_not_preview(self):
        run = Doc(docstatus=1, run_status="Approved", journal_entry=None, allocation_rule="A", posting_date="2026-12-27")
        rule = Doc(docstatus=1)
        self.f.get_doc.side_effect = [run, rule]
        for fn in ("_validate_period", "_validate_project_statuses", "_validate_approved_targets", "_validate_run_sources", "_check_budget", "preview_run"):
            setattr(self.e, fn, Mock())
        self.e.post_run = Mock(side_effect=lambda doc: doc.set("journal_entry", "J"))
        self.f.has_permission = Mock(return_value=True)
        self.assertEqual(self.e.recreate_allocation_journal("R"), "J")
        self.e.preview_run.assert_not_called()
        self.e._validate_approved_targets.assert_called_once_with(run, rule)
        self.e._validate_run_sources.assert_called_once_with(run)
        self.e._check_budget.assert_called_once_with(run, rule, lock=True)
        self.e.post_run.assert_called_once_with(run)

    def test_recreate_rejects_duplicate(self):
        self.f.get_doc.return_value = Doc(docstatus=1, run_status="Journal Draft Created", journal_entry="J")
        with self.assertRaises(Denied):
            self.e.recreate_allocation_journal("R")

    def test_recreate_requires_journal_permission(self):
        self.f.get_doc.return_value = Doc(docstatus=1, run_status="Approved")
        self.f.has_permission = Mock(return_value=False)
        with self.assertRaises(Denied):
            self.e.recreate_allocation_journal("R")

    def test_source_guard_blocks_cancel_and_return(self):
        self.f.db.sql.return_value = [("RUN",)]
        doc = Doc(doctype="Purchase Invoice", name="PI", company="C")
        with self.assertRaises(Denied):
            self.e.guard_allocated_source(doc, "before_cancel")
        self.f.db.sql.assert_called()
        doc.is_return = 1
        doc.return_against = "PI-ORIGINAL"
        with self.assertRaises(Denied):
            self.e.guard_allocated_source(doc, "before_submit")
        self.assertEqual(self.f.db.sql.call_args.args[1], ("Purchase Invoice", "PI-ORIGINAL"))
        self.f.db.sql.return_value = []
        self.e.guard_allocated_source(doc, "before_submit")

    def test_no_guard_on_regular_submission(self):
        self.e.guard_allocated_source(Doc(doctype="Purchase Invoice", name="PI", company="C"), "before_submit")
        self.f.db.sql.assert_not_called()

    def test_invalid_journal_kind(self):
        with self.assertRaises(Denied):
            self.e.delete_draft_allocation_journal("RUN", "Typo")

    def test_rule_version_restore_snapshot(self):
        cls = load("qorg.qorg.doctype.shared_cost_allocation_rule.shared_cost_allocation_rule",
                   "doctype/shared_cost_allocation_rule/shared_cost_allocation_rule.py").SharedCostAllocationRule
        old = Doc(name="OLD", docstatus=1, status="Active", effective_from="2026-01-01", effective_to="2026-12-31", db_set=Mock())
        self.f.get_doc.return_value = old
        self.f.db.exists.return_value = False
        new = Doc(name="NEW", company="C", supersedes_rule="OLD", effective_from="2026-12-01",
                  change_effective_date="2026-12-01", db_set=Mock())
        cls.before_submit(new)
        old.status = "Superseded"
        cls.before_cancel(new)
        old.db_set.assert_called_once_with({"status": "Active", "effective_to": "2026-12-31"}, update_modified=False)

    def test_future_rule_remains_draft(self):
        cls = load("qorg.qorg.doctype.shared_cost_allocation_rule.shared_cost_allocation_rule",
                   "doctype/shared_cost_allocation_rule/shared_cost_allocation_rule.py").SharedCostAllocationRule
        self.f.get_doc.return_value = Doc(docstatus=1, status="Active", effective_from="2026-01-01")
        with self.assertRaises(Denied):
            cls.before_submit(Doc(company="C", supersedes_rule="OLD", effective_from="2027-01-01", change_effective_date="2027-01-01"))


class ContractClosureTests(Base):
    def setUp(self):
        super().setUp()
        self.u.add_months = Mock()
        self.u.today = lambda: "2026-12-27"
        self.m = load("qorg.qorg.unified_contracts.services", "unified_contracts/services.py")
        self.contract = Doc(docstatus=1, qorg_lifecycle_status="Active", start_date="2026-01-01", end_date="2026-12-31",
                            qorg_contract_value=100, qorg_currency="USD", qorg_version_number=1, save=Mock())
        self.contract.meta.is_submittable = True
        self.f.get_doc.return_value = self.contract
        self.doc = Doc(name="AM", contract="C", old_start_date="2026-01-01", old_end_date="2026-12-31",
                       old_contract_value=100, currency="USD", effective_date="2026-12-27", new_contract_value=0,
                       change_contract_value=0, has_value_changed=Mock(return_value=False), signed_amendment="signed.pdf")

    def test_attachment_only_does_not_zero_contract(self):
        self.m.validate_contract_amendment(self.doc, True)
        self.m.apply_contract_amendment(self.doc)
        self.assertEqual(self.contract.qorg_contract_value, 100)
        self.contract.save.assert_not_called()

    def test_explicit_zero_requires_intent_and_validates(self):
        self.doc.change_contract_value = 1
        self.m.validate_contract = Mock()
        with patch.dict(sys.modules, {"qorg.qorg.procurement_contracting.contract_engine": mod("contract_engine", validate_contract=Mock())}):
            self.m.validate_contract_amendment(self.doc, True)
            self.m.apply_contract_amendment(self.doc)
        self.assertEqual(self.contract.qorg_contract_value, 0)
        self.contract.save.assert_called_once_with()

    def test_nonzero_without_value_intent_blocked(self):
        self.doc.new_contract_value = 40
        with self.assertRaises(Denied):
            self.m.validate_contract_amendment(self.doc, True)

    def test_combined_dates_and_stale_snapshot(self):
        self.doc.new_end_date = "2025-12-31"
        with self.assertRaises(Denied):
            self.m.validate_contract_amendment(self.doc, True)
        self.doc.new_end_date = "2027-01-01"
        self.contract.qorg_contract_value = 99
        with self.assertRaises(Denied):
            self.m.validate_contract_amendment(self.doc, True)

    def test_applied_amendment_cannot_be_cancelled(self):
        with self.assertRaises(Denied):
            self.m.guard_cancel_amendment(Doc(status="Applied"))

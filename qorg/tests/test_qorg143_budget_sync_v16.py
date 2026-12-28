"""Regression checks for Budget Line authority and read-only legacy projection."""
import sqlite3
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_remediation import Record, load
from qorg.tests.test_qorg143_security_remediation import Base, Denied, Doc


class BudgetSyncV16Tests(Base):
    def setUp(self):
        super().setUp()
        self.u.flt = lambda value, precision=None: round(float(value or 0), precision) if precision is not None else float(value or 0)
        self.m = load("qorg.qorg.finance_period_control.budget_sync", "finance_period_control/budget_sync.py")
        self.f.db.exists.return_value = False
        self.f.get_all.return_value = []
        self.f.db.get_value.side_effect = lambda dt, *args, **kwargs: (
            Record(year_start_date="2026-01-01", year_end_date="2026-12-31") if dt == "Fiscal Year" else Record(is_group=0, company="C", report_type="Profit and Loss") if dt == "Account" else None
        )
        self.f.get_doc.return_value = Doc(precision=lambda field: 2)
        self.f.get_cached_value = Mock(return_value="USD")
        self.account = {"account": "Expense A", "budget_amount": 100}
        self.key = self.m._sync_key("C", "2026", "P", "Expense A")

    def record(self, **kwargs):
        values = dict(name="B1", account="Expense A", docstatus=0,
                      qorg_sync_key=self.key, qorg_managed_budget=1,
                      from_fiscal_year="2026", to_fiscal_year="2026", budget_amount=80)
        values.update(kwargs)
        return Record(values)

    def plan(self, accounts=None):
        return self.m._prepare_plan("C", "P", "2026", [self.account] if accounts is None else accounts)

    def test_native_one_budget_per_account_key(self):
        rows = self.plan([self.account, {"account": "Expense B", "budget_amount": 50}])
        self.assertEqual([r["action"] for r in rows], ["Create Draft", "Create Draft"])
        self.assertNotEqual(rows[0]["sync_key"], rows[1]["sync_key"])
        self.assertLess(len(self.key), 140)

    def test_balance_sheet_or_group_account_rejected_during_preview(self):
        self.f.db.get_value.side_effect = lambda dt, *a, **kw: (
            Record(year_start_date="2026-01-01", year_end_date="2026-12-31") if dt == "Fiscal Year"
            else Record(is_group=0, company="C", report_type="Balance Sheet")
        )
        with self.assertRaisesRegex(Denied, "Profit and Loss"):
            self.plan()

    def test_native_draft_can_be_updated(self):
        self.f.get_all.return_value = [self.record()]
        self.assertEqual(self.plan()[0]["action"], "Update Draft")

    def test_submitted_budget_never_overwritten(self):
        self.f.get_all.return_value = [self.record(docstatus=1)]
        with self.assertRaisesRegex(Denied, "submitted Budget"):
            self.plan()
        self.f.get_all.return_value = [self.record(docstatus=1, budget_amount=100)]
        self.assertEqual(self.plan()[0]["action"], "Unchanged")

    def test_currency_precision_avoids_spurious_update(self):
        self.f.get_all.return_value = [self.record(docstatus=1, budget_amount=100.0)]
        self.account["budget_amount"] = 100.00000001
        self.assertEqual(self.plan()[0]["action"], "Unchanged")

    def test_unmanaged_overlapping_budget_rejected(self):
        self.f.get_all.return_value = [self.record(qorg_managed_budget=0)]
        with self.assertRaisesRegex(Denied, "not managed"):
            self.plan()

    def test_legacy_key_rejected_without_creating_duplicates(self):
        self.f.db.exists.return_value = True
        with self.assertRaisesRegex(Denied, "legacy project Budget"):
            self.plan()

    def test_cancelled_key_remains_unchanged_and_new_revision_is_distinct(self):
        self.f.db.get_value.side_effect = lambda dt, filters, *args, **kwargs: (
            Record(year_start_date="2026-01-01", year_end_date="2026-12-31") if dt == "Fiscal Year"
            else Record(is_group=0, company="C", report_type="Profit and Loss") if dt == "Account"
            else Record(name="B-OLD", docstatus=2) if filters["qorg_sync_key"] == self.key else None
        )
        self.assertEqual(self.plan()[0]["sync_key"], self.key + "|1")
        self.f.db.set_value.assert_not_called()

    def test_removed_account_requires_explicit_review(self):
        self.f.get_all.return_value = [self.record()]
        with self.assertRaisesRegex(Denied, "no positive source allocation"):
            self.plan([])
        with self.assertRaises(Denied):
            self.plan([{"account": "Expense A", "budget_amount": 0}])

    def test_zero_does_not_create_invalid_budget(self):
        self.assertEqual(self.plan([{"account": "Expense A", "budget_amount": 0}]), [])

    def test_preview_does_not_lock_or_write(self):
        with patch.object(self.m, "_require_v16_schema"), patch.object(
                self.m, "collect_project_budget", return_value=("C", [self.account], [])):
            result = self.m.sync_project_budget("P", "2026", dry_run=True)
        self.assertEqual(result["status"], "Preview")
        self.f.get_doc.return_value.check_permission.assert_called_once_with("read")
        self.f.db.set_value.assert_not_called()
        self.assertFalse(any(call.kwargs.get("for_update") for call in self.f.db.get_value.call_args_list))

    def test_native_drafts_cannot_be_created_from_project_budget(self):
        with self.assertRaisesRegex(Denied, "Budget Line tree"):
            self.m.sync_project_budget("P", "2026")
        with self.assertRaisesRegex(Denied, "Budget Line tree"):
            self.m.sync("P", "2026")
        self.f.db.set_value.assert_not_called()
        self.f.db.get_value.assert_not_called()

    def test_permissions_checked_before_source_details(self):
        self.f.db.get_value.side_effect = None
        self.f.db.get_value.return_value = "C"
        self.f.db.sql.return_value = [Record(budget_line="BL", account=None, amount=100)]
        self.f.get_doc.return_value.check_permission.side_effect = Denied("no access")
        with self.assertRaisesRegex(Denied, "no access"):
            self.m.collect_project_budget("P", "2026", permission_type="read")

    def test_calendar_month_without_fiscal_year_is_included_and_cross_year_blocked(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            create table `tabBudget Line` (name, erpnext_account, project, is_group, status);
            create table `tabBudget Period Allocation` (parent, parenttype, parentfield, budget_period, currency, allocated_amount);
            create table `tabBudget Period` (name, company, fiscal_year, from_date, to_date);
            create table `tabFiscal Year` (name, year_start_date, year_end_date);
            insert into `tabFiscal Year` values ('2026','2026-01-01','2026-12-31');
            insert into `tabBudget Line` values ('BL','EXP','P',0,'Approved');
            insert into `tabBudget Period` values ('JAN','C',NULL,'2026-01-01','2026-01-31');
            insert into `tabBudget Period` values ('FEB','C','2026','2026-02-01','2026-02-28');
            insert into `tabBudget Period` values ('OLD','C',NULL,'2025-01-01','2025-12-31');
            insert into `tabBudget Period Allocation` values ('BL','Budget Line','period_allocations','JAN','USD',100);
            insert into `tabBudget Period Allocation` values ('BL','Budget Line','period_allocations','FEB','USD',50);
            insert into `tabBudget Period Allocation` values ('BL','Budget Line','period_allocations','OLD','USD',500);
        """)
        self.f.db.get_value.side_effect = None
        self.f.db.get_value.return_value = "C"
        self.f.db.sql.side_effect = lambda query, params, **kw: [
            Record(dict(row)) for row in conn.execute(query.replace("%s", "?"), params)
        ]
        self.f.get_doc.return_value = Doc(currency="USD")
        _, accounts, rows = self.m.collect_project_budget("P", "2026", permission_type="read")
        self.assertEqual(accounts, [{"account":"EXP", "budget_amount":150}])
        self.assertEqual(len(rows), 2)
        conn.executescript("""
            insert into `tabBudget Period` values ('CROSS','C',NULL,'2025-12-01','2026-01-31');
            insert into `tabBudget Period Allocation` values ('BL','Budget Line','period_allocations','CROSS','USD',100);
        """)
        with self.assertRaisesRegex(Denied, "cross the selected Fiscal Year"):
            self.m.collect_project_budget("P", "2026", permission_type="read")

    def test_readiness_never_requires_a_native_budget_or_sync_status(self):
        acceptance=load("qorg.qorg.finance_period_control.acceptance", "finance_period_control/acceptance.py")
        self.f.only_for=Mock()
        self.f.db.exists.side_effect=lambda dt,name: name!="Budget"
        self.f.db.sql.return_value=[]
        self.f.db.count.return_value=0
        self.f.get_meta.return_value=Doc(fields=acceptance.REQUIRED_ENTRY_FIELDS).meta
        result=acceptance.readiness_check()
        self.assertTrue(result["ready"])
        self.assertFalse(any("sync queue" in row["check"] for row in result["checks"]))
        self.assertFalse(any(call.args[0]=="Budget" for call in self.f.db.count.call_args_list))

    def test_legacy_submitted_budget_is_advisory_not_required(self):
        acceptance=load("qorg.qorg.finance_period_control.acceptance", "finance_period_control/acceptance.py")
        self.f.only_for=Mock()
        self.f.db.exists.return_value=True
        self.f.db.sql.return_value=[]
        self.f.db.count.side_effect=lambda dt,*a,**kw: 2 if dt=="Budget" else 0
        self.f.get_meta.return_value=Doc(fields=(*acceptance.REQUIRED_ENTRY_FIELDS,"qorg_managed_budget")).meta
        result=acceptance.readiness_check()
        self.assertTrue(result["ready"])
        self.assertEqual(result["advisories"][0]["details"]["submitted_legacy_budgets"],2)

"""Offline regression cases for shared-cost allocation scope and closeout."""
import sys
import unittest
from datetime import timedelta
from types import ModuleType
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_remediation import APP, fake_frappe, load
from qorg.tests.test_qorg143_operational_cycle_closure import Row, ValidationError


class SharedCostClosureTests(unittest.TestCase):
    def setUp(self):
        self.f, utils = fake_frappe()
        self.f._ = lambda value: value
        self.f.throw = Mock(side_effect=lambda message,*a: (_ for _ in ()).throw(ValidationError(message)))
        self.f.whitelist = lambda **kwargs: lambda fn: fn
        self.f.has_permission = Mock(return_value=True)
        self.f.get_all = Mock(return_value=[])
        self.f.get_doc = Mock()
        self.f.get_meta = Mock()
        self.f.db.exists.return_value = False
        utils.add_days=lambda value,days: utils.getdate(value)+timedelta(days=days)
        utils.add_months=Mock()
        utils.date_diff=lambda end,start: (utils.getdate(end)-utils.getdate(start)).days
        utils.now_datetime=Mock()
        utils.flt=lambda value,precision=None: round(float(value or 0),precision) if precision is not None else float(value or 0)
        settings=ModuleType("qorg.qorg.enterprise_foundation.effective_settings")
        self.setting=Mock(return_value=0)
        settings.get_company_effective_setting=self.setting
        scope=patch.dict(sys.modules,{"frappe":self.f,"frappe.utils":utils,
            settings.__name__:settings})
        scope.start()
        self.addCleanup(scope.stop)
        self.v=load("qorg.qorg.shared_cost_allocation.validation","shared_cost_allocation/validation.py")
        self.e=load("qorg.qorg.shared_cost_allocation.engine","shared_cost_allocation/engine.py")

    def test_eligibility_is_intersection_not_wider_donor_dates(self):
        line=Row(eligibility_start_date="2026-04-01",eligibility_end_date="2026-08-31")
        agreement=Row(eligibility_start_date="2026-01-01",eligibility_end_date="2026-12-31")
        start,end=self.v.eligibility_window(line,agreement)
        self.assertEqual((str(start),str(end)),("2026-04-01","2026-08-31"))

    def test_closed_project_requires_authorized_adjustment(self):
        self.f.db.get_value.side_effect=lambda dt,*args,**kw: {
            "Project":Row(company="C",status="Completed"),
            "Budget Line":Row(project="P",funding_agreement=None,is_group=0,status="Approved"),
            "Cost Center":"C",
        }[dt]
        row=Row(idx=1,project="P",cost_center="CC",budget_line="B")
        rule=Row(company="C")
        run=Row(run_type="Adjustment",donor_approval_reference="APPROVAL")
        with self.assertRaisesRegex(ValidationError,"closed"):
            self.v._validate_target(rule,row,run=run)
        self.setting.return_value=1
        self.v._validate_target(rule,row,run=run)
        with self.assertRaisesRegex(ValidationError,"closed"):
            self.v._validate_target(rule,row)
        run.donor_approval_reference=""
        with self.assertRaisesRegex(ValidationError,"closed"):
            self.v._validate_target(rule,row,run=run)

    def test_approved_target_is_rechecked_at_posting(self):
        target=Row(project="P",cost_center="CC",budget_line="B",allow_allocation=1,
                   eligibility_end_date="2026-05-31")
        rule=Row(effective_from="2026-01-01",_allocation_date="2026-06-01",targets=[target])
        run=Row(posting_date="2026-06-01",entries=[Row(project="P",cost_center="CC",budget_line="B",allocated_amount=12)])
        with self.assertRaisesRegex(ValidationError,"after funding eligibility"):
            self.e._validate_approved_targets(run,rule)
        target.eligibility_end_date="2026-12-31"
        self.e._validate_approved_targets(run,rule)
        target.donor_approval_required=1
        with self.assertRaisesRegex(ValidationError,"Donor approval"):
            self.e._validate_approved_targets(run,rule)

    def test_blank_book_and_unassigned_project_are_explicit_filters(self):
        self.e._accounts=lambda rule:(["Expense"],[])
        self.f.db.get_value.return_value="Expense"
        self.f.get_meta.return_value=Row(has_field=lambda field: False)
        row=Row(name="GL1",voucher_type="Journal Entry",voucher_no="JV1",account="Expense",
                debit=12,credit=0,voucher_detail_no="ROW1")
        rule=Row(company="C",source_cost_center="CC",require_unassigned_project=1,
                 source_selection_mode="Filtered GL Entries",selected_vouchers=[],allocation_category="Shared Operating Cost")
        run=Row(company="C",name="R",period_start="2026-06-01",period_end="2026-06-30",run_type="Regular")
        calls=[]
        def rows(dt,**kwargs):
            if dt=="GL Entry":
                calls.append(kwargs["filters"])
                return [row]
            return []
        self.f.get_all.side_effect=rows
        found=self.e._source_rows(run,rule)
        self.assertEqual(found[0].available_amount,12)
        self.assertEqual(calls[0]["finance_book"],["is","not set"])
        self.assertEqual(calls[0]["project"],["is","not set"])

    def test_combined_selection_does_not_bypass_voucher_type(self):
        self.e._accounts=lambda rule:(["Expense"],[])
        self.f.db.get_value.return_value="Expense"
        self.f.get_meta.return_value=Row(has_field=lambda field: False)
        rule=Row(company="C",source_cost_center="CC",voucher_types="Journal Entry",
                 source_selection_mode="Filtered GL Entries plus Selected Vouchers",allocation_category="Shared Operating Cost",
                 selected_vouchers=[Row(voucher_type="Purchase Invoice",voucher_no="PINV1",include=1)])
        run=Row(company="C",name="R",period_start="2026-06-01",period_end="2026-06-30",run_type="Regular")
        with self.assertRaisesRegex(ValidationError,"No eligible General Ledger"):
            self.e._source_rows(run,rule)
        self.assertEqual(sum(c.args[0]=="GL Entry" for c in self.f.get_all.call_args_list),1)

    def test_adjustment_requires_matching_posted_original_and_reason(self):
        rule=Row(name="RULE",company="C")
        run=Row(run_type="Adjustment",adjustment_of="ORIG",period_start="2026-06-01",period_end="2026-06-30")
        self.f.get_doc.return_value=Row(name="ORIG",company="C",allocation_rule="RULE",docstatus=1,
            run_status="Posted",period_start=run.period_start,period_end=run.period_end)
        with self.assertRaisesRegex(ValidationError,"Reason"):
            self.e._validate_adjustment(run,rule)
        run.adjustment_reason="Correct approved calculation"
        self.e._validate_adjustment(run,rule)
        self.f.get_doc.return_value.status="Reversed"
        self.f.get_doc.return_value.run_status="Reversed"
        with self.assertRaisesRegex(ValidationError,"posted allocation"):
            self.e._validate_adjustment(run,rule)

    def test_indirect_non_adjustment_overlap_guard(self):
        self.f.db.get_value.return_value="C"
        self.f.get_doc.return_value=Row(allocation_category="Indirect Cost Recovery")
        self.f.db.exists.return_value="PREVIOUS"
        with self.assertRaisesRegex(ValidationError,"already covers"):
            self.e.prepare_submission(Row(name="RUN",allocation_rule="RULE",run_type="Final Closeout",
                period_start="2026-06-01",period_end="2026-06-30"))
        self.assertEqual(self.f.db.exists.call_args.args[1]["run_type"],["in",["Regular","Final Closeout"]])

    def test_original_cannot_reverse_while_adjustment_is_live(self):
        self.f.db.exists.return_value="ADJUSTMENT"
        with self.assertRaisesRegex(ValidationError,"dependent adjustments"):
            self.e._check_dependent_adjustments(Row(name="ORIG"))

    def test_frequency_and_posting_order_validated_for_native_run(self):
        rule=Row(frequency="Monthly",effective_from="2026-01-01")
        doc=Row(run_type="Regular",period_start="2026-06-01",period_end="2026-07-15",posting_date="2026-07-15")
        with self.assertRaisesRegex(ValidationError,"cannot exceed"):
            self.e._validate_period(doc,rule)
        doc.period_end="2026-06-30"
        doc.posting_date="2026-06-29"
        with self.assertRaisesRegex(ValidationError,"before Period End"):
            self.e._validate_period(doc,rule)

    def test_effective_rate_row_controls_base_method(self):
        rule=Row(indirect_base_method="Eligible Direct Expense")
        self.assertEqual(self.e._rate_base_method(rule,Row(eligible_base_method="Modified Total Direct Cost")),
                         "Modified Total Direct Cost")
        self.assertEqual(self.e._rate_base_method(rule,Row()),"Eligible Direct Expense")

    def test_changed_rule_dialog_passes_required_fields(self):
        js=(APP/"doctype/shared_cost_allocation_rule/shared_cost_allocation_rule.js").read_text()
        self.assertIn('fieldname:"change_reason"',js)
        self.assertIn('fieldname:"donor_approval_reference"',js)
        self.assertIn("source_rule:frm.doc.name,...values",js)

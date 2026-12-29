"""Batch 9 isolated report-scope tests; no live database or Frappe site."""
from unittest.mock import Mock
from qorg.tests.test_qorg143_security_remediation import Base, Denied, Doc
from qorg.tests.test_qorg143_remediation import load, Record

HELPER = "qorg.qorg.enterprise_foundation.report_security"


class ReportScopeTests(Base):
    def setUp(self):
        super().setUp()
        self.f._dict = Record
        self.f.has_permission = Mock(return_value=True)
        self.f.get_list = Mock(side_effect=lambda dt, **kw: ["C1"] if dt == "Company" else ["R1"])
        self.f.db.sql.return_value = []
        self.scope = load(HELPER, "enterprise_foundation/report_security.py")

    def report(self, name):
        return load("qorg.qorg.report." + name + "." + name, f"report/{name}/{name}.py")

    def test_visible_company_uses_native_list(self):
        self.assertEqual(self.scope.visible_companies(), ["C1"])
        self.f.get_list.assert_called_once_with("Company", pluck="name", limit_page_length=0)

    def test_foreign_company_denied_even_manager(self):
        self.f.get_roles.return_value = ["System Manager"]
        with self.assertRaises(Denied):
            self.scope.require_company("C2")

    def test_missing_company_denied(self):
        with self.assertRaises(Denied):
            self.scope.require_company(None)

    def test_no_company_returns_empty(self):
        self.f.get_list.side_effect = None
        self.f.get_list.return_value = []
        self.assertEqual(self.scope.visible_companies(), [])

    def test_parent_scope_uses_native_list(self):
        params = {}
        self.assertEqual(self.scope.parent_condition("Ledger", "l", params, {"company":"C1"}), "l.name in %(qorg_readable_l)s")
        self.assertEqual(params, {"qorg_readable_l": ("R1",)})
        self.f.get_list.assert_called_once_with("Ledger", filters={"company":"C1"}, pluck="name", limit_page_length=0)

    def test_parent_without_read_role_denied(self):
        self.f.has_permission.return_value = False
        with self.assertRaises(Denied):
            self.scope.parent_condition("Ledger", "l", {})
        self.f.get_list.assert_not_called()

    def test_empty_parent_never_unrestricted(self):
        self.f.get_list.side_effect = None
        self.f.get_list.return_value = []
        params = {}
        self.assertEqual(self.scope.parent_condition("Ledger", "l", params), "1=0")
        self.assertEqual(params, {})

    def test_positional_parent_bind_order(self):
        cond, vals = ["l.company=%s"], ["C1"]
        self.scope.append_parent_scope(cond, vals, "Ledger", "l")
        self.assertEqual(cond, ["l.company=%s", "l.name in %s"])
        self.assertEqual(vals, ["C1", ("R1",)])

    def test_cross_period_denied_before_sql(self):
        with self.assertRaises(Denied):
            self.report("cross_period_reconciliation").execute({"company":"C2"})
        self.f.db.sql.assert_not_called()

    def test_cross_period_applies_parent_and_cancelled_scope(self):
        self.report("cross_period_reconciliation").execute({"company":"C1","budget_period":"BP"})
        sql, params = self.f.db.sql.call_args.args
        self.assertIn("cl.docstatus<2", sql)
        self.assertIn("cl.name in %s", sql)
        self.assertEqual(params, ("C1", ("R1",), "BP"))

    def test_cost_distribution_uses_own_records(self):
        self.report("cost_distribution_exceptions").execute({"company":"C1"})
        sql, params = self.f.db.sql.call_args.args
        self.assertIn("name in %(qorg_readable_)s", sql)
        self.assertEqual(params["qorg_readable_"], ("R1",))

    def test_accrual_no_company_uses_visible_scopes(self):
        self.report("service_and_allowance_accrual_register").execute({})
        sql, params = self.f.db.sql.call_args.args
        self.assertIn("a.name in %(qorg_readable_a)s", sql)
        self.assertEqual(params["qorg_readable_a"], ("R1",))
        self.assertIn("company", self.f.get_list.call_args.kwargs["filters"])

    def test_mobility_manager_not_unrestricted(self):
        self.f.get_roles.return_value = ["Fleet Manager"]
        m = load("qorg.qorg.employee_mobility.report_utils", "employee_mobility/report_utils.py")
        params = {}
        sql = m.company_condition("t", {}, params, "Vehicle Trip")
        self.assertIn("t.name in", sql)
        self.assertEqual(params["companies"], ("C1",))
        self.assertEqual(params["qorg_readable_t"], ("R1",))

    def test_mobility_empty_companies_deny(self):
        self.f.get_list.side_effect = None
        self.f.get_list.return_value = []
        m = load("qorg.qorg.employee_mobility.report_utils", "employee_mobility/report_utils.py")
        self.assertEqual(m.company_condition("t", {}, {}, "Vehicle Trip"), "1=0")

    def test_legacy_budget_rejects_other_company(self):
        self.u.nowdate=lambda:"2026-12-26"
        with self.assertRaises(Denied):
            self.report("budget_versus_actual").execute_legacy({"company":"C2"})

    def test_legacy_budget_queries_only_visible_company_projects(self):
        self.u.nowdate=lambda:"2026-12-26"
        self.f.get_list.side_effect=lambda dt,**kw: {"Company":["C1"],"Project":["P1"],"Budget Line":[]}[dt]
        self.report("budget_versus_actual").execute_legacy({"company":"C1"})
        self.assertEqual(self.f.get_list.call_args.kwargs["filters"],{"project":["in",("P1",)]})

    def test_period_performance_summary_accepts_rows(self):
        period=Doc(name="BP1",company="C1",from_date="2026-01-01",to_date="2026-12-31")
        line=Doc(name="BL1",currency="EUR",base_currency="USD",exchange_rate=2,status="Approved",
                 period_allocations=[Record(budget_period="BP1",allocated_amount=50,currency="EUR")])
        self.f.get_doc.side_effect=lambda dt,name:period if dt=="Budget Period" else line
        self.f.get_cached_value=Mock(return_value="USD")
        self.f.db.sql.return_value=[Record(budget_line="BL1",budget_line_name="Line",project="P1",is_group=0,budget=100,recognition_basis="Expense Only")]
        m=self.report("budget_period_performance")
        m.actual_for_line=Mock(return_value=20)
        m.period_balances=Mock(return_value=[Record(budget_line="BL1",amount=30)])
        result=m.execute({"company":"C1","budget_period":"BP1"})
        self.assertEqual(result[1][0].available,50)
        self.assertEqual(result[4][0]["value"],100)
        period.check_permission.assert_called_once_with("read")

    def test_planned_fixed_amount_remains_without_runs(self):
        self.f.get_list.side_effect=lambda dt,**kw: {"Company":["C1"],"Shared Cost Allocation Rule":["RULE1"],"Shared Cost Allocation Run":[]}[dt]
        self.f.get_doc.return_value=Doc(name="RULE1",allocation_method="Fixed Amount",targets=[Record(allow_allocation=1,project="P1",budget_line="B1",fixed_amount=50)])
        m=self.report("planned_versus_actual_allocation")
        result=m.execute({"company":"C1","from_date":"2026-01-01","to_date":"2026-12-31"})
        self.assertEqual(result[1][0]["planned"],50)
        self.assertEqual(result[1][0]["actual"],0)
        self.f.db.sql.assert_not_called()


class FeedbackPrivacyTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.employee_mobility.fleet_permissions", "employee_mobility/fleet_permissions.py")
        self.f.get_roles.return_value = ["Fleet User"]
        self.doc = Doc(name="FB-1", reviewer="EMP-2", confidential=1, docstatus=0, vehicle_trip="TR-1")
        self.stored = Record(reviewer="EMP-2", reviewer_user="bob", docstatus=0, confidential=1)
        self.f.db.get_value.side_effect = lambda dt, *a, **kw: "EMP-1" if dt == "Employee" else self.stored
        self.f.db.escape = lambda s: repr(s)

    def test_operator_list_excludes_other_confidential_feedback(self):
        sql = self.m.feedback_query()
        self.assertIn("confidential,1)=0", sql)
        self.assertIn("EMP-1", sql)
        self.assertIn("reviewer_user", sql)

    def test_operator_cannot_open_confidential_feedback(self):
        self.assertFalse(self.m.has_feedback(self.doc, ptype="read"))

    def test_operator_cannot_unset_confidential_flag(self):
        self.doc.confidential=0
        self.assertFalse(self.m.has_feedback(self.doc, ptype="write"))

    def test_reviewer_can_read_and_submit_own_feedback(self):
        self.doc.reviewer="EMP-1"
        self.stored.reviewer="EMP-1"
        self.stored.reviewer_user="alice"
        self.assertTrue(self.m.has_feedback(self.doc, ptype="read"))
        self.assertTrue(self.m.has_feedback(self.doc, ptype="submit"))

    def test_forged_reviewer_cannot_access_other_feedback(self):
        self.doc.reviewer="EMP-1"
        self.assertFalse(self.m.has_feedback(self.doc, ptype="write"))

    def test_manager_can_read_confidential_feedback_but_not_write_or_submit_draft(self):
        self.f.get_roles.return_value=["Fleet Manager"]
        self.assertTrue(self.m.has_feedback(self.doc, ptype="read"))
        self.assertFalse(self.m.has_feedback(self.doc, ptype="write"))
        self.assertFalse(self.m.has_feedback(self.doc, ptype="submit"))

    def test_operator_cannot_create_on_behalf_of_passenger_directly(self):
        self.doc.is_new.return_value=True
        self.assertFalse(self.m.has_feedback(self.doc, ptype="create"))
        self.doc.reviewer="EMP-1"
        self.assertTrue(self.m.has_feedback(self.doc, ptype="create"))

    def test_manager_can_cancel_and_review_submitted_but_not_submit(self):
        self.f.get_roles.return_value=["Fleet Manager"]
        self.stored.docstatus=1
        self.assertTrue(self.m.has_feedback(self.doc, ptype="cancel"))
        self.assertTrue(self.m.has_feedback(self.doc, ptype="write"))
        self.assertFalse(self.m.has_feedback(self.doc, ptype="submit"))

class CrossReportPresentationTests(Base):
    """Shared report normalization and optional related-source scope."""
    def setUp(self):
        super().setUp()
        self.f.has_permission = Mock(return_value=True)
        self.f.get_list = Mock(return_value=[])
        self.scope = load(HELPER, "enterprise_foundation/report_security.py")
        self.titles = load("qorg.qorg.project_management.report_link_titles", "project_management/report_link_titles.py")
        self.f.get_meta.return_value = Record(title_field="title", show_title_field_in_link=1, has_field=lambda _: True)

    def test_optional_source_never_reads_without_role(self):
        self.f.has_permission.return_value=False
        self.assertEqual(self.scope.optional_readable_rows("Salary Slip",fields=["name"]),[])
        self.f.get_list.assert_not_called()

    def test_optional_source_permission_error_does_not_widen_query(self):
        self.f.get_list.side_effect=Denied
        self.assertEqual(self.scope.optional_readable_rows("Salary Slip",fields=["name"]),[])
        self.f.get_all.assert_not_called()

    def test_reports_legacy_positional_signature_is_supported(self):
        columns=[{"fieldname":"number","fieldtype":"Int"},{"fieldname":"empty","fieldtype":"Data"}]
        result=self.titles.finalize_report_result(columns,[{"number":0}],None,None,[],1)
        self.assertEqual(len(result[0]),1)
        self.assertTrue(result[0][0]["sticky"])
        self.assertEqual(result[-1],1)

    def test_empty_report_preserves_column_metadata(self):
        cols=[{"fieldname":"a"},{"fieldname":"b"}]
        result=self.titles.finalize_report_result((cols,[]))
        self.assertEqual(len(result[0]),2)

    def test_title_lookup_respects_native_list_permissions(self):
        columns=[{"fieldname":"ref","fieldtype":"Link","options":"Employee"}]
        rows=[{"ref":"E1"},{"ref":"E2"}]
        self.f.get_list.side_effect=None
        self.f.get_list.return_value=[Record(name="E1",title="Visible")]
        self.titles.finalize_report_result((columns,rows))
        self.assertEqual(rows[0]["ref__title"],"Visible")
        self.assertNotIn("ref__title",rows[1])
        self.f.get_all.assert_not_called()

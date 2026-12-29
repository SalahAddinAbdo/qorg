"""Regression coverage of native link scopes and stored-record authorization."""
from unittest.mock import Mock

from qorg.tests.test_qorg143_remediation import Record, load
from qorg.tests.test_qorg143_security_remediation import Base, Doc, install_native_scope_mock


class NativeScopeTests(Base):
    def setUp(self):
        super().setUp()
        self.native = {"Company": [
            Record(doc="C1", applicable_for=None),
            Record(doc="C1-Child", applicable_for=None),
            Record(doc="C2", applicable_for="Purchase Invoice"),
        ]}
        install_native_scope_mock(self, lambda: self.native)
        self.f.db.escape.side_effect = repr
        self.f.db.get_value.return_value = "E1"
        self.m = load("qorg.qorg.payroll_workforce_allocation.permissions", "payroll_workforce_allocation/permissions.py")

    def test_company_scope_includes_native_tree_values_not_other_doctype(self):
        self.f.get_roles.return_value = ["HR Manager"]
        query = self.m.policy_query()
        self.assertIn("'C1-Child'", query)
        self.assertNotIn("'C2'", query)
        doc = Doc(doctype="Payroll Cost Policy", company="C1-Child")
        self.assertTrue(self.m.has_policy_permission(doc))
        doc.company = "C2"
        self.assertFalse(self.m.has_policy_permission(doc))

    def test_cannot_move_run_from_hidden_company(self):
        self.f.get_roles.return_value = ["Payroll Manager"]
        doc = Doc(doctype="Payroll Allocation Run", company="C1", name="RUN-1")
        self.f.db.get_value.return_value = "C2"
        self.assertFalse(self.m.has_payroll_run_permission(doc, ptype="write"))
        self.f.db.get_value.return_value = "C1"
        self.assertTrue(self.m.has_payroll_run_permission(doc, ptype="write"))

    def test_effort_history_read_without_edit(self):
        doc = Doc(doctype="Monthly Effort Certification", company="C1", employee="E1", docstatus=1)
        self.assertTrue(self.m.has_effort_permission(doc))
        self.assertFalse(self.m.has_effort_permission(doc, ptype="write"))
        doc.docstatus = 2
        self.assertTrue(self.m.has_effort_permission(doc))

    def test_employee_cannot_read_null_employee_plan(self):
        self.f.db.get_value.return_value = None
        self.assertFalse(self.m.has_plan_permission(Doc(doctype="Workforce Funding Plan", company="C1", employee=None)))
        self.assertIn("1=0", self.m.plan_query())


class SensitiveRecordTests(Base):
    def setUp(self):
        super().setUp()
        self.f.db.escape.side_effect = repr
        self.f.db.get_value.return_value = "E1"

    def test_employee_document_list_excludes_restricted_levels(self):
        m = load("qorg.qorg.employee_lifecycle.document_permissions", "employee_lifecycle/document_permissions.py")
        query = m.query_condition()
        self.assertIn("'Confidential'", query)
        self.assertNotIn("Highly Confidential", query)
        for level in ("Normal", "Internal", "Confidential"):
            self.assertTrue(m.has_permission(Doc(subject_doctype="Employee", subject_name="E1", confidentiality_level=level), ptype="read"))
        for level in ("Highly Confidential", "Restricted", None):
            self.assertFalse(m.has_permission(Doc(subject_doctype="Employee", subject_name="E1", confidentiality_level=level), ptype="read"))

    def test_contract_list_includes_party_user_and_null_nonconfidential(self):
        m = load("qorg.qorg.unified_contracts.permissions", "unified_contracts/permissions.py")
        self.assertIn("party_user", m.contract_query_condition())
        self.assertIn("coalesce", m.contract_query_condition())
        self.assertTrue(m.contract_has_permission(Doc(qorg_confidential=1, party_user="alice"), ptype="read"))
        self.assertFalse(m.contract_has_permission(Doc(qorg_confidential=1, party_user="bob"), ptype="read"))

    def test_forged_mobility_owner_and_employee_rejected(self):
        m = load("qorg.qorg.employee_mobility.permissions", "employee_mobility/permissions.py")
        self.f.db.get_value.side_effect = lambda dt, *a, **kw: "E1" if dt == "Employee" else Record(employee="E2", owner="bob")
        doc = Doc(doctype="Employee Time Permission", name="T1", employee="E1", owner="alice")
        self.assertFalse(m.has_permission(doc, ptype="write"))
        self.f.db.get_value.side_effect = lambda dt, *a, **kw: "E1" if dt == "Employee" else "E2"
        fleet = load("qorg.qorg.employee_mobility.fleet_permissions", "employee_mobility/fleet_permissions.py")
        self.assertFalse(fleet.has_request(Doc(doctype="Vehicle Request", name="V1", requester="E1"), ptype="write"))
        self.assertFalse(fleet.has_trip(Doc(doctype="Vehicle Trip", name="V2", driver="E1"), ptype="write"))

    def test_guest_cannot_see_mobility_records(self):
        fleet = load("qorg.qorg.employee_mobility.fleet_permissions", "employee_mobility/fleet_permissions.py")
        for query in (fleet.request_query, fleet.trip_query, fleet.feedback_query):
            self.assertEqual(query("Guest"), "1=0")


class PayrollReportTests(Base):
    def test_run_children_only_read_from_native_readable_parents(self):
        m = load("qorg.qorg.payroll_workforce_allocation.reporting", "payroll_workforce_allocation/reporting.py")
        self.f.get_list = Mock(return_value=["R1", "R2"])
        self.f.has_permission.side_effect = lambda *a, **kw: kw["doc"] == "R1"
        self.assertEqual(m.readable_run_names({"docstatus": 1}), ["R1"])

    def test_summary_of_aggregate_role_excludes_unallocated_salary_total(self):
        self.f._dict = Record
        m = load("qorg.qorg.report.payroll_workforce_distribution_analysis.payroll_workforce_distribution_analysis", "report/payroll_workforce_distribution_analysis/payroll_workforce_distribution_analysis.py")
        m.assert_report_access = Mock(return_value={"aggregate_only": True})
        m.validate_filters = m.require_company = Mock()
        m.get_salary_slips = Mock(return_value=[Record(name="S1")])
        m.get_allocations = m.get_salary_components = Mock(return_value=[])
        m.get_donor_map = Mock(return_value={})
        total = Record(row_kind="Employee Total", employee="E1", gross_pay=1000)
        detail = Record(row_kind="Project Detail", employee="E1", gross_pay=200, allocated_amount=200)
        m.build_rows = Mock(return_value=[total, detail])
        m.apply_view = m.get_columns = m.get_chart = m.get_message = Mock()
        result = m.execute({"company":"C1"})
        summary = {x["label"]: x["value"] for x in result[4]}
        self.assertEqual(summary["Gross Payroll"], 200)
        self.assertEqual(summary["Allocated Payroll"], 200)

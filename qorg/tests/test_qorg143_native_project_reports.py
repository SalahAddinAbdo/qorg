"""Native report entrypoint regressions, with mocked data APIs."""
import ast
from unittest.mock import Mock
from qorg.tests.test_qorg143_security_remediation import Base
from qorg.tests.test_qorg143_remediation import APP, Record, load

REPORTS = (
    "beneficiary_reach", "change_control", "closure_readiness", "compliance_assurance",
    "indicator_performance", "project_budget", "project_data_quality",
    "project_portfolio_overview", "project_progress", "project_risks_issues",
)


class NativeProjectReports(Base):
    def setUp(self):
        super().setUp()
        self.f._dict = Record
        self.f.get_list = Mock(return_value=[])
        self.f.get_all = Mock(return_value=[])
        self.f.get_meta.return_value = Record(has_field=lambda _: False, fields=[])
        self.f.db.exists.return_value = False
        self.f.db.sql.return_value = []
        load("qorg.qorg.enterprise_foundation.report_security", "enterprise_foundation/report_security.py")
        load("qorg.qorg.employee_mobility.report_utils", "employee_mobility/report_utils.py")
        load("qorg.qorg.project_management.report_link_titles", "project_management/report_link_titles.py")

    def module(self, name):
        return load("qorg.qorg.report."+name+"."+name, f"report/{name}/{name}.py")

    def test_all_native_reports_execute_without_server_script_api(self):
        for name in REPORTS:
            with self.subTest(report=name):
                self.f.get_all.reset_mock()
                self.f.db.sql.reset_mock()
                result = self.module(name).execute({"project": ["missing"], "projects": ["missing"]})
                self.assertEqual(len(result), 6)
                self.assertIsInstance(result[0], list)
                self.assertTrue(result[0])
                self.assertEqual(result[1], [])
                self.assertEqual(result[-1], 1)
                self.f.db.sql.assert_not_called()

    def test_reports_contain_native_read_only_entrypoints(self):
        for name in REPORTS:
            with self.subTest(report=name):
                tree=ast.parse((APP/"report"/name/(name+".py")).read_text())
                self.assertTrue(any(isinstance(n,ast.FunctionDef) and n.name=="execute" for n in tree.body))
                self.assertFalse(any(isinstance(n,ast.ImportFrom) and n.module=="frappe.utils.safe_exec" for n in tree.body))
                for n in ast.walk(tree):
                    if isinstance(n,ast.Call) and ast.unparse(n.func)=="frappe.db.sql":
                        self.assertIsInstance(n.args[0],ast.Constant)
                        self.assertTrue(n.args[0].value.strip().upper().startswith("SELECT "))
                    if isinstance(n,ast.Call):
                        self.assertNotIn(ast.unparse(n.func), {"frappe.db.set_value","frappe.db.commit","frappe.db.delete","frappe.delete_doc","frappe.new_doc"})

    def test_quality_report_skips_schema_scan_without_visible_projects(self):
        self.module("project_data_quality").execute({"projects":["missing"]})
        self.f.get_all.assert_not_called()

    def test_completed_checkbox_zero_is_not_defaulted_to_one(self):
        for report,doctype,record,view in (
            ("change_control","Project Change Request",Record(name="C1",project="P1",status="Implemented",workflow_state="Pending",implementation_status="Implemented",docstatus=1),"Change Register"),
            ("compliance_assurance","Project Compliance Deliverable",Record(name="D1",project="P1",status="Approved",workflow_state="Pending",docstatus=1),"Deliverable Register"),
        ):
            with self.subTest(report=report):
                self.f.get_list.side_effect=lambda dt,**kw: [Record(name="P1",project_name="Test",status="Open")] if dt=="Project" else [record] if dt==doctype else []
                module=self.module(report)
                # Verify the detail rows; the executive view can retain project summaries.
                result=module.execute({"include_completed":0,"view":view})
                self.assertFalse(any(r.get("name")==record.name or r.get("change_request")==record.name or r.get("deliverable")==record.name for r in result[1]))
                included=module.execute({"include_completed":1,"view":view})
                self.assertNotEqual(result[1],included[1])

    def test_empty_scope_never_reads_related_records(self):
        for report in ("change_control", "closure_readiness", "compliance_assurance", "beneficiary_reach", "indicator_performance"):
            with self.subTest(report=report):
                self.f.get_list.reset_mock()
                self.f.get_all.reset_mock()
                result = self.module(report).execute({})
                self.assertEqual(result[1], [])
                self.assertTrue(all(call.args[0] == "Project" for call in self.f.get_list.call_args_list))
                self.f.get_all.assert_not_called()

    def test_manager_filter_eliminating_projects_never_broadens_scope(self):
        for report in ("change_control", "closure_readiness", "compliance_assurance"):
            with self.subTest(report=report):
                self.f.get_list.reset_mock()
                self.f.get_list.side_effect = lambda dt, **kw: [Record(name="P1", status="Open", custom_project_manager="E1")] if dt == "Project" else [Record(name="Hidden")]
                result = self.module(report).execute({"project_managers": ["E2"]})
                self.assertEqual(result[1], [])
                self.assertTrue(all(call.args[0] == "Project" for call in self.f.get_list.call_args_list))

    def test_beneficiary_scope_and_independent_cancelled_filter(self):
        self.f.get_list.side_effect = lambda dt, **kw: ["P1"] if dt == "Project" and kw.get("pluck") else []
        self.module("beneficiary_reach").execute({"projects":["P1","P2"],"include_cancelled":1})
        query = next(call.kwargs["filters"] for call in self.f.get_list.call_args_list if call.args[0] == "Project Beneficiary Plan")
        self.assertIn(["Project Beneficiary Plan", "docstatus", "in", [1,2]], query)
        self.assertIn(["Project Beneficiary Plan", "project", "in", ["P1"]], query)

    def test_cancelled_plan_does_not_displace_active_plan_or_count_as_duplicate(self):
        m = self.module("beneficiary_reach")
        selected, counts = m._current_plans([Record(name="C", project="P1", docstatus=2), Record(name="A", project="P1", docstatus=1), Record(name="H", project="P2", docstatus=2)])
        self.assertEqual(selected["P1"].name, "A")
        self.assertEqual(selected["P2"].name, "H")
        self.assertEqual(counts, {"P1": 1})

    def test_indicator_scope_only_permitted_project(self):
        self.f.get_list.side_effect = lambda dt, **kw: ["P1"] if dt == "Project" else []
        self.module("indicator_performance").execute({"project":["P1","P2"]})
        query = next(call.kwargs["filters"] for call in self.f.get_list.call_args_list if call.args[0] == "Project Indicator")
        self.assertEqual(query["project"], ["in", ["P1"]])

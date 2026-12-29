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

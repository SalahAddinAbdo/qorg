import ast
from pathlib import Path

import frappe
from frappe.tests import IntegrationTestCase

ROOT = Path(__file__).parents[3]
REPORTS = (
    "driver_rating",
    "fleet_actions",
    "time_balance",
    "time_review",
    "time_actions",
    "travel_finance",
    "travel_review",
    "travel_settlement",
    "travel_follow_up",
    "vehicle_moves",
    "vehicle_usage",
)

# Only these names are local mutable containers whose use-before-assignment
# previously caused real report failures. `values` is intentionally excluded:
# it is an imported helper function in fleet_actions.py, not a local variable.
TRACKED_LOCAL_NAMES = {"v", "c", "params", "conditions"}


class TestMobilityReports(IntegrationTestCase):
    def test_no_report_uses_local_query_containers_before_assignment(self):
        for folder in REPORTS:
            path = ROOT / "qorg" / "report" / folder / f"{folder}.py"
            tree = ast.parse(path.read_text(encoding="utf-8"))
            function = next(
                node
                for node in tree.body
                if isinstance(node, ast.FunctionDef) and node.name == "execute"
            )
            locally_stored = {
                node.id
                for node in ast.walk(function)
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
            }
            tracked = TRACKED_LOCAL_NAMES & locally_stored
            assigned = set()

            for statement in function.body:
                loaded = {
                    node.id
                    for node in ast.walk(statement)
                    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
                }
                used_before_assignment = (loaded & tracked) - assigned
                self.assertFalse(
                    used_before_assignment,
                    (
                        folder,
                        sorted(used_before_assignment),
                        sorted(loaded),
                        sorted(assigned),
                    ),
                )
                assigned.update(
                    node.id
                    for node in ast.walk(statement)
                    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
                )

    def test_every_report_execute_returns_valid_contract(self):
        frappe.set_user("Administrator")
        company = frappe.db.get_value("Company", {}, "name")

        for folder in REPORTS:
            execute = frappe.get_attr(
                f"qorg.qorg.report.{folder}.{folder}.execute"
            )
            filters = {
                "from_date": "2026-01-01",
                "to_date": "2026-12-31",
                "as_on": "2026-12-31",
                "view": "Full",
            }
            if company:
                filters["company"] = [company]

            result = execute(filters)
            self.assertIsInstance(result, tuple, folder)
            self.assertEqual(len(result), 5, folder)

            columns, data, message, chart, report_summary = result
            self.assertIsInstance(columns, list, folder)
            self.assertIsInstance(data, list, folder)
            self.assertTrue(chart is None or isinstance(chart, dict), folder)
            self.assertTrue(
                report_summary is None or isinstance(report_summary, list),
                folder,
            )

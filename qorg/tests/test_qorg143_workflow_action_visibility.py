"""Isolated regression for visibility of QOrg workflow transitions."""
from __future__ import annotations

import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


class TestWorkflowActionVisibility(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "qorg/workflow/actions.py"
        tree = ast.parse(path.read_text())
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == "get_assigned_workflow_actions")
        node.decorator_list = []
        self.doc = Mock()
        self.frappe = SimpleNamespace(session=SimpleNamespace(user="owner@example.com"),
                                      get_doc=Mock(return_value=self.doc))
        self.read = Mock()
        self.responsible = Mock()
        self.rows = [
            {"action": "Submit for Review", "allow_self_approval": 1},
            {"action": "Activate", "allow_self_approval": 0},
            {"action": "Return to Draft", "allow_self_approval": 0},
        ]
        self.transitions = Mock(return_value=self.rows)
        self.approval = Mock(side_effect=lambda user, doc, row: bool(row["allow_self_approval"]))
        ns = {"frappe": self.frappe, "_": lambda value: value,
              "_clean_required": lambda value, label: value.strip(),
              "_clean": lambda value: value.strip(),
              "_validate_document_access": self.read,
              "_validate_current_responsible_user": self.responsible,
              "get_transitions": self.transitions,
              "has_approval_access": self.approval}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), ns)
        self.actions = ns[node.name]

    def test_owner_only_sees_permitted_intake(self):
        self.assertEqual(self.actions("Funding Agreement", "UAT"), [{"action": "Submit for Review"}])
        self.frappe.get_doc.assert_called_once_with("Funding Agreement", "UAT")
        self.read.assert_called_once_with(self.doc)
        self.responsible.assert_called_once_with(self.doc)

    def test_independent_approver_sees_allowed_actions(self):
        self.approval.side_effect = None
        self.approval.return_value = True
        self.assertEqual(len(self.actions("Funding Agreement", "UAT")), 3)

    def test_no_transitions_returns_empty(self):
        self.transitions.return_value = None
        self.assertEqual(self.actions("Funding Agreement", "UAT"), [])

    def test_permission_denied_before_enumerating(self):
        self.read.side_effect = PermissionError
        with self.assertRaises(PermissionError):
            self.actions("Funding Agreement", "UAT")
        self.transitions.assert_not_called()

    def test_responsibility_denied_before_enumerating(self):
        self.responsible.side_effect = PermissionError
        with self.assertRaises(PermissionError):
            self.actions("Funding Agreement", "UAT")
        self.transitions.assert_not_called()

    def test_client_uses_server_authorization(self):
        path = Path(__file__).resolve().parents[1] / "public/js/document_workflow.js"
        source = path.read_text()
        self.assertIn("qorg.qorg.workflow.actions.get_assigned_workflow_actions", source)
        self.assertNotIn('frappe.xcall("frappe.model.workflow.get_transitions"', source)


if __name__ == "__main__":
    unittest.main()

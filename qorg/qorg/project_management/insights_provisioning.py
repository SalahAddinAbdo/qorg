"""Provision upgrade-safe Project tabs for QOrg operational insights."""
from __future__ import annotations

from qorg.qorg.enterprise_foundation.idempotent_provisioning import create_custom_fields_if_changed


def provision_project_insights():
    create_custom_fields_if_changed({
        "Project": [
            {
                "fieldname": "qorg_operations_tab", "label": "Operations", "fieldtype": "Tab Break",
                "insert_after": "connections_tab", "is_system_generated": 1, "module": "QOrg",
            },
            {
                "fieldname": "qorg_operations_html", "label": "Project Operations", "fieldtype": "HTML",
                "insert_after": "qorg_operations_tab", "is_system_generated": 1, "module": "QOrg",
            },
            {
                "fieldname": "qorg_finance_tab", "label": "Budget and Funding", "fieldtype": "Tab Break",
                "insert_after": "qorg_operations_html", "is_system_generated": 1, "module": "QOrg",
            },
            {
                "fieldname": "qorg_finance_html", "label": "Project Finance", "fieldtype": "HTML",
                "insert_after": "qorg_finance_tab", "is_system_generated": 1, "module": "QOrg",
            },
            {
                "fieldname": "qorg_cycles_tab", "label": "Document Cycles", "fieldtype": "Tab Break",
                "insert_after": "qorg_finance_html", "is_system_generated": 1, "module": "QOrg",
            },
            {
                "fieldname": "qorg_cycles_html", "label": "Document Cycles", "fieldtype": "HTML",
                "insert_after": "qorg_cycles_tab", "is_system_generated": 1, "module": "QOrg",
            },
        ]
    }, update=True)


def provision_employee_insights():
    create_custom_fields_if_changed({
        "Employee": [
            {"fieldname": "qorg_project_work_tab", "label": "Projects and Workload", "fieldtype": "Tab Break", "insert_after": "connections_tab", "is_system_generated": 1, "module": "QOrg"},
            {"fieldname": "qorg_project_work_html", "label": "Projects and Workload", "fieldtype": "HTML", "insert_after": "qorg_project_work_tab", "is_system_generated": 1, "module": "QOrg"},
        ]
    }, update=True)

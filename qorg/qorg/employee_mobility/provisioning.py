from __future__ import annotations

import frappe

from qorg.qorg.employee_mobility import (
    fleet_notify,
    fleet_setup,
    fleet_workflow,
    indexes,
    message_templates,
    notifications,
    print_setup,
    travel_setup,
    travel_workflow,
    workflows,
)
from qorg.qorg.employee_mobility.workflow_fields import ensure_workflow_fields

DEFAULT_TYPES = (
    {
        "type_code": "PERSONAL",
        "type_name": "Personal Permission",
        "type_kind": "Personal",
        "uses_balance": 1,
        "requires_checkout": 1,
        "requires_return": 1,
        "default_treatment": "Use Permission Balance",
    },
    {
        "type_code": "OFFICIAL",
        "type_name": "Official Duty",
        "type_kind": "Official Duty",
        "uses_balance": 0,
        "paid_time": 1,
        "requires_project": 1,
        "default_treatment": "No Deduction",
    },
)


def provision():
    """Provision Employee Mobility in strict dependency order.

    Order is intentional and must not be collapsed into a single expression:
    records and custom fields -> workflow fields -> workflow masters/workflows ->
    templates -> notifications -> indexes/print defaults.
    """
    result = {}

    result["types"] = _ensure_default_types()

    # Fields referenced by workflows, conditions, recipients, and notifications
    # must exist before any dependent record is validated or saved.
    result["travel_fields"] = travel_setup.provision()
    result["fleet_fields"] = fleet_setup.provision()
    result["workflow_fields"] = ensure_workflow_fields()

    # Workflow provisioners create only missing roles, states, actions, and prompts
    # before creating/updating the Workflow records.
    result["time_workflow"] = workflows.provision()
    result["travel_workflows"] = travel_workflow.provision()
    result["fleet_workflows"] = fleet_workflow.provision()

    # Templates precede notifications so supported Notification records can link
    # to an existing managed template without clearing an existing fallback body.
    result["feedback_template"] = _ensure_default_feedback_template()
    result["templates"] = message_templates.provision(frappe)
    result["time_notifications"] = notifications.provision()
    result["fleet_notifications"] = fleet_notify.provision()

    # Physical indexes and print defaults are last because they depend on the
    # completed schema but are not dependencies for workflow/notification saves.
    result["indexes"] = indexes.provision()
    result["print"] = print_setup.provision()

    return result


def _ensure_default_types():
    result = []
    for spec in DEFAULT_TYPES:
        existing = frappe.db.exists("Time Permission Type", spec["type_code"])
        if existing:
            result.append({"name": existing, "status": "preserved"})
            continue
        doc = frappe.new_doc("Time Permission Type")
        doc.update(spec)
        doc.active = 1
        doc.flags.ignore_permissions = True
        doc.insert()
        result.append({"name": doc.name, "status": "created"})
    return result


def after_migrate():
    return provision()


def _ensure_default_feedback_template():
    """Initial generic questionnaire only; never overwrite user templates."""
    if frappe.get_all("Feedback Template", pluck="name", limit_page_length=1):
        return "preserved"
    template = frappe.new_doc("Feedback Template")
    template.template_name = "Standard Trip Feedback"
    template.active = 1
    for category, criterion, weight in (
        ("Driver", "Safe and responsible driving", 25),
        ("Driver", "Compliance with planned route and instructions", 15),
        ("Driver", "Professional conduct and courtesy", 20),
        ("Driver", "Punctuality and communication", 10),
        ("Vehicle", "Cleanliness and condition", 15),
        ("Service", "Overall trip organization", 15),
    ):
        template.append("items", {"category": category, "criterion": criterion, "weight": weight})
    template.insert(ignore_permissions=True)
    return template.name

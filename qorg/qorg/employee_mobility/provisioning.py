import frappe
from qorg.qorg.employee_mobility import notifications, workflows, travel_setup, fleet_setup, fleet_notify, fleet_workflow, travel_workflow, indexes, print_setup, message_templates

DEFAULT_TYPES = (
    {"type_code": "PERSONAL", "type_name": "Personal Permission", "type_kind": "Personal", "uses_balance": 1,
     "requires_checkout": 1, "requires_return": 1, "default_treatment": "Use Permission Balance"},
    {"type_code": "OFFICIAL", "type_name": "Official Duty", "type_kind": "Official Duty", "uses_balance": 0,
     "paid_time": 1, "requires_project": 1, "default_treatment": "No Deduction"},
)


def provision():
    created = []
    for spec in DEFAULT_TYPES:
        if frappe.db.exists("Time Permission Type", spec["type_code"]):
            continue
        doc = frappe.new_doc("Time Permission Type")
        doc.update(spec)
        doc.active = 1
        doc.flags.ignore_permissions = True
        doc.insert()
        created.append(doc.name)
    return {"types": created, "workflow": workflows.provision(), "notifications": notifications.provision(), "travel": travel_setup.provision(), "fleet": fleet_setup.provision(), "fleet_workflow": fleet_workflow.provision(), "fleet_notifications": fleet_notify.provision(), "travel_workflows": travel_workflow.provision(), "indexes": indexes.provision(), "print": print_setup.provision(), "templates": message_templates.provision(frappe)}


def after_migrate():
    return provision()

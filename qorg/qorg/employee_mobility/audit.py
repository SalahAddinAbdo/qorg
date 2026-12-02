import frappe

REQUIRED_DOCTYPES = ("Time Permission Type", "Time Permission Policy", "Employee Time Permission", "Time Permission Ledger", "Travel Task", "Travel Companion", "Travel Fund", "Travel Settings", "Travel Result", "Travel Report", "Vehicle Request", "Vehicle Trip", "Vehicle Inspection", "Trip Feedback", "Fleet Settings", "Feedback Template", "Inspection Template", "Driver Profile")
REQUIRED_REPORTS = ("Time Balance", "Time Review", "Travel Review", "Travel Finance", "Vehicle Moves", "Fleet Actions", "Driver Rating", "Vehicle Usage", "Time Actions", "Travel Follow-up", "Travel Settlement")
REQUIRED_NOTIFICATIONS = ("Time Approval", "Time Result")


def audit_runtime():
    checks = []
    for name in REQUIRED_DOCTYPES:
        checks.append({"type": "DocType", "name": name, "passed": bool(frappe.db.exists("DocType", name))})
    for name in REQUIRED_REPORTS:
        checks.append({"type": "Report", "name": name, "passed": bool(frappe.db.exists("Report", name))})
    for name in REQUIRED_NOTIFICATIONS:
        checks.append({"type": "Notification", "name": name, "passed": bool(frappe.db.exists("Notification", name))})
    checks.append({"type": "Workflow", "name": "Time Permission", "passed": bool(frappe.db.exists("Workflow", "Time Permission"))})
    duplicates = frappe.db.sql("""select employee, source_doctype, source_name, source_event, count(*) total
        from `tabTime Permission Ledger` where docstatus=1
        group by employee, source_doctype, source_name, source_event having count(*) > 1""", as_dict=True) if frappe.db.exists("DocType", "Time Permission Ledger") else []
    checks.append({"type": "Integrity", "name": "Unique Ledger Events", "passed": not duplicates, "details": duplicates})
    return {"passed": all(row["passed"] for row in checks), "checks": checks}

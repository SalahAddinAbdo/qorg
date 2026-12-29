import frappe
from frappe.utils import add_days, nowdate, getdate, get_url_to_form


def _sent_today(reference_doctype, reference_name, subject):
    return bool(frappe.db.exists("Email Queue", {
        "reference_doctype": reference_doctype,
        "reference_name": reference_name,
        "subject": subject,
        "creation": [">=", nowdate()],
    }))


def send_inventory_reminders():
    configured = frappe.db.get_single_value("Stock Settings", "custom_custody_reminder_days")
    days = max(0, int(configured if configured not in (None, "") else 7))
    records = frappe.get_all(
        "Asset Custody",
        filters={
            "docstatus": 1,
            "custody_status": ["in", ["Active", "Return Due", "Overdue"]],
            "expected_return_date": ["<=", add_days(nowdate(), days)],
        },
        fields=["name", "asset", "custodian", "company", "expected_return_date", "custody_status"],
    )
    template = frappe.get_doc("Email Template", "Custody Return Reminder")
    for row in sorted(records, key=lambda row: (row.asset, row.name)):
        frappe.db.get_value("Asset", row.asset, "name", for_update=True)
        frappe.db.get_value("Asset Custody", row.name, "name", for_update=True)
        doc = frappe.get_doc("Asset Custody", row.name)
        if doc.docstatus != 1 or doc.custody_status not in ("Active", "Return Due", "Overdue") or not doc.expected_return_date:
            continue
        target = due_status(doc.expected_return_date, nowdate(), days)
        if doc.custody_status != target:
            doc.db_set("custody_status", target, update_modified=False)
            from .asset_control import sync_asset_custody
            if frappe.db.get_value("Asset", doc.asset, "custom_current_custody") == doc.name:
                sync_asset_custody(doc, True)
        if target == "Active" or not doc.custodian:
            continue
        email = frappe.db.get_value("Employee", row.custodian, "company_email") or frappe.db.get_value("Employee", row.custodian, "personal_email")
        if not email:
            continue
        context = {
            "doc": doc,
            "name": row.name,
            "record_url": get_url_to_form("Asset Custody", row.name),
            "company": row.company,
        }
        subject = frappe.render_template(template.subject, context)
        if _sent_today("Asset Custody", row.name, subject):
            continue
        body = template.response if frappe.get_meta("Email Template").has_field("response") else getattr(template, "response_html", "")
        frappe.sendmail(
            recipients=[email],
            subject=subject,
            message=frappe.render_template(body or "", context),
            reference_doctype="Asset Custody",
            reference_name=row.name,
        )


def due_status(expected_return_date, as_of, warning_days):
    expected = getdate(expected_return_date)
    if expected < getdate(as_of):
        return "Overdue"
    if expected <= getdate(add_days(as_of, warning_days)):
        return "Return Due"
    return "Active"

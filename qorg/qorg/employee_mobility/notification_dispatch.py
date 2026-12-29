"""Use native Notification evaluation and delivery, scoped to managed mobility rules."""
import frappe
from frappe.utils import add_days, cint, getdate, nowdate

SETTLEMENT_STATES = ("Employee Payable", "Employee Recoverable", "Partially Settled")


class MobilityNotificationMixin:
    """Do not alter recipients on unrelated or explicitly customized routes."""

    def get_list_of_recipients(self, doc, context):
        recipients, cc, bcc = super().get_list_of_recipients(doc, context)
        from .notifications import NOTIFICATIONS
        from .fleet_notify import NOTICES
        from .notify_setup import default_recipient_route

        spec = next((s for s in (*NOTIFICATIONS, *NOTICES) if s["name"] == self.name), None)
        if not spec or not default_recipient_route(self, spec) or doc.doctype != spec["doctype"]:
            return recipients, cc, bcc
        return permitted_email_recipients(doc, recipients), cc, bcc


def permitted_email_recipients(doc, recipients):
    from frappe.permissions import has_user_permission

    if not recipients:
        return []
    users = frappe.get_all("User", filters={"email": ["in", list(recipients)], "enabled": 1},
                           fields=["name", "email"])
    allowed = set()
    for row in users:
        user = row.name
        if user == "Guest":
            continue
        if (frappe.has_permission(doc.doctype, "read", doc=doc, user=user, print_logs=False)
                and (user == "Administrator" or has_user_permission(doc, user=user, ptype="read"))):
            allowed.add(row.email.casefold())
    return [email for email in recipients if email.casefold() in allowed]


def _custom_notification(name, doc):
    """Only dispatch the enabled managed Custom event; never send by hand."""
    if not frappe.db.exists("Notification", name):
        return False
    rule = frappe.get_doc("Notification", name)
    if (not rule.enabled or rule.module != "QOrg" or rule.is_standard
            or rule.document_type != doc.doctype or rule.event != "Custom"):
        return False
    from frappe.email.doctype.notification.notification import evaluate_alert
    evaluate_alert(doc, rule, "Custom")
    return True


def queue_settlement_notice(request, previous, current):
    if (previous == current or current not in SETTLEMENT_STATES
            or any(getattr(frappe.flags, flag, False) for flag in ("in_install", "in_migrate", "in_patch"))):
        return
    name = request.name
    # Financial balances must persist even if an outbound notification fails.
    def enqueue():
        try:
            frappe.enqueue("qorg.qorg.employee_mobility.notification_dispatch.notify_settlement",
                           queue="short", name=name, expected_status=current)
        except Exception:
            frappe.log_error(title="Travel settlement notification could not be queued")
    frappe.db.after_commit.add(enqueue)


def notify_settlement(name, expected_status):
    from .travel_state import is_open_submitted
    if not frappe.db.exists("Travel Request", name):
        return
    doc = frappe.get_doc("Travel Request", name)
    if (expected_status in SETTLEMENT_STATES and is_open_submitted(doc)
            and doc.qorg_settlement_status == expected_status):
        _custom_notification("Settlement Due", doc)


def report_due_date(actual_return, days):
    # Zero means the return date; only an unset value receives the default.
    return add_days(getdate(actual_return), 5 if days is None else max(0, cint(days)))


def remind_missing_travel_reports():
    """One attempt on the due day or following day, only without an active report."""
    from .settings import travel_settings
    from .travel_state import is_open_submitted

    today = getdate(nowdate())
    settings = frappe.get_cached_doc("Travel Settings")
    if not settings.require_report:
        return
    return_day = add_days(today, -(5 if settings.report_due_days is None else max(0, cint(settings.report_due_days))))
    names = frappe.get_all("Travel Request", filters=[
        ["docstatus", "=", 1], ["qorg_returned", "=", 1],
        ["qorg_actual_return", ">=", str(add_days(return_day, -1)) + " 00:00:00"],
        ["qorg_actual_return", "<", str(add_days(return_day, 1)) + " 00:00:00"],
    ], pluck="name")
    for name in sorted(names):
        doc = frappe.get_doc("Travel Request", name, for_update=True)
        if (not is_open_submitted(doc) or not doc.qorg_returned or not doc.qorg_actual_return
                or getdate(report_due_date(doc.qorg_actual_return, settings.report_due_days)) not in (today, getdate(add_days(today, -1)))
                or doc.qorg_missing_report_reminder_on
                or not travel_settings(doc.company)["enabled"]
                or frappe.db.exists("Travel Report", {"travel_request": name, "docstatus": ["<", 2]})):
            continue
        if _custom_notification("Missing Travel Report", doc):
            # Record an evaluation attempt, not proof of SMTP delivery.
            frappe.db.set_value("Travel Request", name, "qorg_missing_report_reminder_on", today, update_modified=False)

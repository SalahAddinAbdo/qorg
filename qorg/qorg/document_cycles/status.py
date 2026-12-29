from __future__ import annotations
from frappe.utils import flt, getdate, today

# Explicit states avoid treating Unpaid as Paid or intermediate
# procurement "Submission Closed" as completion of the whole process.
CANCELLED = {"cancelled", "canceled", "reversed", "withdrawn"}
REJECTED = {"rejected", "disqualified", "failed", "implementation failed"}
BLOCKED = {"on hold", "hold", "blocked", "stopped", "suspended"}
PARTIAL = {"partially completed", "partially received", "partially billed",
           "partially paid", "partly paid", "partly received", "partly billed"}
COMPLETED = {"complete", "completed", "closed", "paid", "accepted", "approved",
             "applied", "implemented", "returned", "resolved", "acknowledged",
             "fully released", "commenced", "finance verified", "locked",
             "verified", "verified with limitations", "settled"}
APPROVAL_NOT_COMPLETION = {"Physical Verification", "Project Change Request", "Project Workplan Activity",
                           "Project Result", "Project Indicator", "Budget Line", "Contract Amendment"}
ACTIVE = {"active", "open", "in progress", "overdue", "unpaid", "unpaid and discounted",
          "to receive and bill", "to receive", "to bill", "to deliver and bill",
          "to deliver", "unpaid and overdue", "delayed", "under mitigation",
          "under investigation", "under evaluation", "under review", "pending handover",
          "return due", "damage review", "loss review", "discrepancy review",
          "counting", "recount required", "reported", "submission closed",
          "opening completed", "award approved", "setup approved",
          "technical evaluation approved", "financial evaluation approved",
          "combined evaluation completed", "published or invited",
          "employee certified", "supervisor approved", "purchase order created"}


def normalize_status(row, *, submittable=True, active_workflow_state=None):
    """Normalize the business status and native document state, never stale workflow text."""
    docstatus = int(row.get("docstatus") or 0)
    low = str(row.get("status") or "").strip().lower()
    if docstatus == 2:
        return "Cancelled"
    if low in REJECTED or (docstatus == 0 and str(active_workflow_state or "").strip().lower() in REJECTED):
        return "Rejected"
    if submittable and docstatus == 0:
        return "Draft" if not low or low.startswith("draft") else "Pending"
    if low in CANCELLED:
        return "Cancelled"
    if low in BLOCKED:
        return "Blocked"
    if low in PARTIAL:
        return "Partially Completed"
    if low == "approved" and row.get("doctype") in APPROVAL_NOT_COMPLETION:
        return "In Progress"
    if low in COMPLETED:
        return "Completed"
    if low in ACTIVE or docstatus == 1:
        return "In Progress"
    if low in {"not started", "inactive"}:
        return "Not Started"
    return "Draft" if not low or low.startswith("draft") else "Pending"


def completion_metrics(row):
    values = {}
    for key in ("per_received", "per_billed", "per_paid"):
        if key in row and row.get(key) is not None:
            values[key] = flt(row.get(key))
    if row.get("outstanding_amount") is not None:
        values["outstanding_amount"] = flt(row.get("outstanding_amount"))
    return values


def is_overdue(row, *, submittable=True, active_workflow_state=None):
    due = row.get("due_date") or row.get("schedule_date") or row.get("valid_till")
    if not due or normalize_status(row, submittable=submittable, active_workflow_state=active_workflow_state) in {"Completed", "Cancelled", "Rejected"}:
        return False
    try:
        return getdate(due) < getdate(today())
    except Exception:
        return False

from __future__ import annotations
from frappe.utils import flt, getdate, today


def normalize_status(row):
    """Map heterogeneous document states to a stable UI state."""
    docstatus = int(row.get("docstatus") or 0)
    status = str(row.get("workflow_state") or row.get("status") or "").strip()
    low = status.lower()
    if docstatus == 2 or low in {"cancelled", "canceled"}:
        return "Cancelled"
    if any(token in low for token in ("reject", "disqualif", "failed")):
        return "Rejected"
    if any(token in low for token in ("hold", "block", "stopped")):
        return "Blocked"
    if any(token in low for token in ("partial", "partly")):
        return "Partially Completed"
    if docstatus == 0:
        return "Draft" if not low or low == "draft" else "Pending"
    if any(token in low for token in ("complete", "closed", "paid", "accepted", "approved")):
        return "Completed"
    if docstatus == 1:
        return "In Progress"
    return "Not Started"


def completion_metrics(row):
    values = {}
    for key in ("per_received", "per_billed", "per_paid"):
        if key in row and row.get(key) is not None:
            values[key] = flt(row.get(key))
    if row.get("outstanding_amount") is not None:
        values["outstanding_amount"] = flt(row.get("outstanding_amount"))
    return values


def is_overdue(row):
    due = row.get("due_date") or row.get("schedule_date") or row.get("valid_till")
    if not due or normalize_status(row) in {"Completed", "Cancelled", "Rejected"}:
        return False
    try:
        return getdate(due) < getdate(today())
    except Exception:
        return False

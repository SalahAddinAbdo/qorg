"""Personal review requests based on native Frappe shares and mentions.

These are not workflow approvals. A read flag alone is not evidence of
a response. Only named recipients and permission-checked documents qualify.
"""
from __future__ import annotations

import frappe
from frappe.utils import get_datetime


def _rows(doctype, filters, fields):
    """These internal audit reads are strictly recipient/reference scoped."""
    start = 0
    while True:
        rows = frappe.get_all(doctype, filters=filters, fields=fields,
                             order_by="creation desc, name asc", limit_start=start, limit_page_length=200)
        yield from rows
        if len(rows) < 200:
            return
        start += len(rows)


def _latest(events, doctype, name, timestamp):
    if not doctype or not name or not timestamp:
        return
    key = (doctype, name)
    if key not in events or get_datetime(timestamp) > get_datetime(events[key]):
        events[key] = timestamp


def _share_events(user):
    if not frappe.db.exists("DocType", "DocShare"):
        return {}
    events = {}
    for row in _rows("DocShare", {"user": user, "everyone": 0, "read": 1, "owner": ["!=", user]},
                     ["name", "share_doctype", "share_name", "creation", "modified", "write"]):
        dt, name = row.get("share_doctype"), row.get("share_name")
        if not dt or not name:
            continue
        # A Task shared read-only is visibility, not assigned work. A direct
        # mention remains independently actionable even with read-only access.
        if dt == "Task" and not row.get("write"):
            continue
        # Assignment can silently create a share. Do not bring a closed
        # assignment back as an unsolicited review request.
        explicit = (frappe.db.exists("Notification Log", {"type": "Share", "for_user": user,
                     "document_type": dt, "document_name": name, "creation": [">=", row.get("creation")]})
                    if frappe.db.exists("DocType", "Notification Log") else None)
        # Supervisor visibility is not a request to take action. Only exclude
        # shares tracked as app-managed, not independent manual sharing.
        if (not explicit and dt == "Task" and row.get("name")
                and frappe.db.exists("DocType", "Managed Task Share")
                and frappe.db.exists("Managed Task Share", {
                    "task": name, "user": user, "docshare": row["name"], "active": 1})):
            continue
        if not explicit and frappe.db.exists("DocType", "ToDo") and frappe.db.exists("ToDo", {
                "allocated_to": user, "reference_type": dt, "reference_name": name}):
            continue
        _latest(events, dt, name, row.get("modified") or row.get("creation"))
    return events


def _mention_events(user):
    events = {}
    if frappe.db.exists("DocType", "Notification Log"):
        meta = frappe.get_meta("Notification Log")
        has_source = all(meta.has_field(f) for f in ("source_doctype", "source_name"))
        fields = ["document_type", "document_name", "creation", "from_user"]
        if has_source:
            fields += ["source_doctype", "source_name"]
        for row in _rows("Notification Log", {"type": "Mention", "for_user": user}, fields):
            if row.get("from_user") == user:
                continue
            if has_source and row.get("source_doctype") == "Comment" and row.get("source_name"):
                comment = frappe.db.get_value("Comment", row["source_name"],
                    ["reference_doctype", "reference_name", "content"], as_dict=True)
                if not comment or comment.get("reference_doctype") != row.get("document_type") or comment.get("reference_name") != row.get("document_name"):
                    continue
                from frappe.desk.notifications import extract_mentions
                try:
                    if user not in extract_mentions(comment.get("content") or ""):
                        continue
                except (KeyError, ValueError):
                    continue
            _latest(events, row.get("document_type"), row.get("document_name"), row.get("creation"))
    # Direct mentions still count when the recipient has disabled notifications.
    # Never interpret plain text or a substring as an actual mention.
    if frappe.db.exists("DocType", "Comment"):
        from frappe.desk.notifications import extract_mentions
        for row in _rows("Comment", {"comment_type": "Comment", "content": ["like", f"%{user}%"]},
                         ["reference_doctype", "reference_name", "content", "creation", "modified", "owner"]):
            if row.get("owner") == user:
                continue
            dt, name = row.get("reference_doctype"), row.get("reference_name")
            if not dt or not name or not frappe.db.exists("DocType", dt) or not frappe.has_permission(dt, "read", doc=name):
                continue
            try:
                mentioned = user in extract_mentions(row.get("content") or "")
            except (KeyError, ValueError):
                mentioned = False
            if mentioned:
                _latest(events, dt, name, row.get("creation"))
    return events


def has_responded(doctype, name, doc, user, since):
    """A subsequent save, version or authored comment is evidence of action."""
    if doc.get("modified_by") == user and doc.get("modified") and get_datetime(doc.get("modified")) > get_datetime(since):
        return True
    if frappe.db.exists("DocType", "Version") and frappe.db.exists("Version", {
            "ref_doctype": doctype, "docname": name, "owner": user, "creation": [">", since]}):
        return True
    if frappe.db.exists("DocType", "Comment") and frappe.db.exists("Comment", {
            "reference_doctype": doctype, "reference_name": name, "owner": user,
            "comment_type": "Comment", "creation": [">", since]}):
        return True
    return False


def review_items(context, kind):
    from qorg.qorg.experience.context import document_company_keys
    if context.get("scope") == "management":
        return []
    user = frappe.session.user
    if not user or user == "Guest" or context.get("user") != user:
        return []
    events = _share_events(user) if kind == "share" else _mention_events(user)
    permitted = {}
    for (doctype, name), since in events.items():
        if not frappe.db.exists("DocType", doctype) or not frappe.db.exists(doctype, name):
            continue
        meta = frappe.get_meta(doctype)
        if meta.istable or meta.issingle or not frappe.has_permission(doctype, "read", doc=name):
            continue
        permitted[(doctype, name)] = since
    company = context.get("company")
    if company:
        company_keys = document_company_keys(
            [{"doctype": dt, "name": name} for dt, name in permitted],
            doctype_field="doctype", name_field="name", company=company)
        permitted = {key: since for key, since in permitted.items() if key in company_keys}
    results = []
    for (doctype, name), since in permitted.items():
        doc = frappe.get_doc(doctype, name)
        if (kind == "share" and doctype == "Task"
                and str(doc.get("status") or "").strip().casefold() in
                {"completed", "closed", "cancelled", "canceled", "template"}):
            continue
        if int(doc.get("docstatus") or 0) == 2 or has_responded(doctype, name, doc, user, since):
            continue
        results.append({"key": f"{doctype}:{name}", "label": f"{frappe._(doctype)}: {name}",
                        "description": frappe._("Shared for your review" if kind == "share" else "Mentioned in a comment"),
                        "severity": "info", "action_kind": "review",
                        "assignee": user, "assignment_known": False,
                        "route": ["Form", doctype, name]})
    return results if context.get("complete") else results[:context["limit"]]

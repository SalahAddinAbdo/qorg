import frappe
from frappe.utils import cint, get_datetime, now_datetime


def get_context(context):
    context.no_cache = 1
    context.portal_enabled = bool(cint(
        frappe.db.get_single_value("Buying Settings", "qorg_enable_procurement_portal")
    ))
    context.show_closed_section = context.portal_enabled and bool(cint(
        frappe.db.get_single_value("Buying Settings", "qorg_show_closed_procurement_notices")
    ))
    context.show_closed_empty_state = bool(cint(
        frappe.db.get_single_value("Buying Settings", "qorg_show_closed_procurement_empty_state")
    ))
    closed_limit = max(1, min(int(
        frappe.db.get_single_value("Buying Settings", "qorg_closed_procurement_limit") or 6
    ), 50))
    search = (frappe.form_dict.get("search") or "").strip()
    notice_type = (frappe.form_dict.get("notice_type") or "").strip()
    procurement_type = (frappe.form_dict.get("procurement_type") or "").strip()
    now = now_datetime()

    common_filters = {"docstatus": 1}
    if notice_type:
        common_filters["notice_type"] = notice_type
    or_filters = None
    if search:
        like = f"%{search}%"
        or_filters = {"title": ["like", like], "summary": ["like", like], "name": ["like", like]}

    fields = ["name", "title", "notice_type", "deadline", "route", "summary", "procurement_process"]
    open_filters = dict(common_filters, published=1)
    open_filters["deadline"] = [">", now]
    closed_filters = dict(common_filters)
    closed_filters["deadline"] = ["<=", now]

    if not context.portal_enabled:
        context.notices = []
        context.closed_notices = []
        context.filters = {"search": search, "notice_type": notice_type, "procurement_type": procurement_type}
        context.notice_types = []
        context.procurement_types = ["Goods", "Services", "Works", "Consultancy", "Mixed"]
        return context

    open_notices = frappe.get_all(
        "Procurement Notice", filters=open_filters, or_filters=or_filters,
        fields=fields, order_by="deadline asc", limit_page_length=0,
    )
    closed_notices = frappe.get_all(
        "Procurement Notice", filters=closed_filters, or_filters=or_filters,
        fields=fields, order_by="deadline desc", limit_page_length=50,
    )
    notices = open_notices + closed_notices
    process_names = list({row.procurement_process for row in notices if row.procurement_process})
    process_map = {
        row.name: row for row in frappe.get_all(
            "Procurement Process", filters={"name": ["in", process_names]},
            fields=["name", "procurement_type", "procurement_method", "currency"],
            limit_page_length=0,
        )
    } if process_names else {}
    for row in notices:
        process = process_map.get(row.procurement_process)
        row.procurement_type = process.procurement_type if process else None

    if procurement_type:
        open_notices = [row for row in open_notices if row.procurement_type == procurement_type]
        closed_notices = [row for row in closed_notices if row.procurement_type == procurement_type]

    context.notices = open_notices
    context.closed_notices = closed_notices[:closed_limit] if context.show_closed_section else []
    context.filters = {"search": search, "notice_type": notice_type, "procurement_type": procurement_type}
    context.notice_types = sorted(set(frappe.get_all(
        "Procurement Notice", filters={"docstatus": 1}, pluck="notice_type", limit_page_length=0
    )))
    context.procurement_types = ["Goods", "Services", "Works", "Consultancy", "Mixed"]
    return context

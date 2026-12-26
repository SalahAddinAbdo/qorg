import frappe
from frappe import _
from frappe.utils import getdate
from qorg.qorg.employee_mobility.report_utils import add_multi, company_condition, donut, summary, validate_dates

def execute(filters=None):
    f = frappe._dict(filters or {})
    start, end = validate_dates(f)
    params = {"from_date": start, "to_date": end}
    conditions = ["rp.docstatus=1", "rp.report_date between %(from_date)s and %(to_date)s", company_condition("rp",f,params,"Travel Report")]
    add_multi(conditions, params, "rp.project", "projects", f.project)
    add_multi(conditions, params, "rs.owner_user", "owners", f.owner_user)
    add_multi(conditions, params, "rs.status", "statuses", f.status)
    data = frappe.db.sql(
        f"""select rs.parent travel_report,rp.travel_request,rp.employee,rp.employee_name,rp.project,
        rs.activity,rs.next_action,rs.owner_user,rs.due_date,rs.status,rs.task,rs.completion
        from `tabTravel Result` rs join `tabTravel Report` rp on rp.name=rs.parent
        where {' and '.join(conditions)} and coalesce(rs.next_action,'')!=''
        order by rs.due_date,rs.status""", params, as_dict=True,
    )
    columns = [
        {"label": _("Travel Report"), "fieldname": "travel_report", "fieldtype": "Link", "options": "Travel Report", "width": 140},
        {"label": _("Travel Request"), "fieldname": "travel_request", "fieldtype": "Link", "options": "Travel Request", "width": 140},
        {"label": _("Employee"), "fieldname": "employee", "fieldtype": "Link", "options": "Employee", "width": 120},
        {"label": _("Employee Name"), "fieldname": "employee_name", "width": 170},
        {"label": _("Activity"), "fieldname": "activity", "width": 180},
        {"label": _("Next Action"), "fieldname": "next_action", "width": 220},
        {"label": _("Action Owner"), "fieldname": "owner_user", "fieldtype": "Link", "options": "User", "width": 150},
        {"label": _("Due Date"), "fieldname": "due_date", "fieldtype": "Date", "width": 100},
        {"label": _("Status"), "fieldname": "status", "width": 100},
        {"label": _("Task"), "fieldname": "task", "fieldtype": "Link", "options": "Task", "width": 130},
        {"label": _("Completion"), "fieldname": "completion", "fieldtype": "Percent", "width": 95},
    ]
    open_count = sum(x.status not in ("Completed", "Cancelled") for x in data)
    overdue = sum(bool(x.due_date and getdate(x.due_date) < getdate() and x.status not in ("Completed", "Cancelled")) for x in data)
    chart = donut(["Open", "Completed", "Cancelled"], [open_count, sum(x.status == "Completed" for x in data), sum(x.status == "Cancelled" for x in data)], "Actions")
    return columns, data, None, chart, [summary("Open Actions", open_count, "Orange"), summary("Overdue", overdue, "Red")]

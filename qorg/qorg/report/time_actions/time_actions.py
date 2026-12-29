import frappe
from frappe import _
from qorg.qorg.employee_mobility.report_utils import add_multi, company_condition, donut, summary, validate_dates

def execute(filters=None):
    f = frappe._dict(filters or {})
    start, end = validate_dates(f)
    params = {"from_date": start, "to_date": end}
    conditions = [
        company_condition("p",f,params,"Employee Time Permission"),
        "p.docstatus=1",
        "p.permission_date between %(from_date)s and %(to_date)s",
        "p.permission_status in ('HR Review','Action Pending','Ready to Close')",
    ]
    add_multi(conditions, params, "p.employee", "employees", f.employee)
    add_multi(conditions, params, "p.custom_current_responsible_user", "owners", f.owner_user)
    selected_actions = add_multi([], params, "p.treatment", "actions", f.action_type)
    if selected_actions:
        action_conditions = []
        if "HR Review" in selected_actions:
            action_conditions.append("p.permission_status='HR Review'")
        if "Ready to Close" in selected_actions:
            action_conditions.append("p.permission_status='Ready to Close'")
        other = [x for x in selected_actions if x not in ("HR Review", "Ready to Close")]
        if other:
            params["treatments"] = tuple(other)
            action_conditions.append("p.treatment in %(treatments)s")
        conditions.append("(" + " or ".join(action_conditions) + ")")
    data = frappe.db.sql(
        f"""select p.name,p.employee,p.employee_name,p.permission_date,p.permission_type,
        p.permission_status,p.reconciliation_status,p.treatment,p.excess_minutes,p.processing_status,
        p.custom_current_responsible_user
        from `tabEmployee Time Permission` p
        where {' and '.join(conditions)} order by p.permission_date,p.employee""",
        params, as_dict=True,
    )
    columns = [
        {"label": _("Permission"), "fieldname": "name", "fieldtype": "Link", "options": "Employee Time Permission", "width": 150},
        {"label": _("Employee"), "fieldname": "employee", "fieldtype": "Link", "options": "Employee", "width": 125},
        {"label": _("Employee Name"), "fieldname": "employee_name", "width": 170},
        {"label": _("Date"), "fieldname": "permission_date", "fieldtype": "Date", "width": 100},
        {"label": _("State"), "fieldname": "permission_status", "width": 120},
        {"label": _("Reconciliation"), "fieldname": "reconciliation_status", "width": 125},
        {"label": _("Treatment"), "fieldname": "treatment", "width": 130},
        {"label": _("Excess Minutes"), "fieldname": "excess_minutes", "fieldtype": "Int", "width": 105},
        {"label": _("Responsible"), "fieldname": "custom_current_responsible_user", "fieldtype": "Link", "options": "User", "width": 160},
    ]
    chart = donut(["HR Review", "Action Pending", "Ready to Close"], [sum(x.permission_status == state for x in data) for state in ("HR Review", "Action Pending", "Ready to Close")], "Actions")
    return columns, data, None, chart, [summary("Open Actions", len(data), "Orange"), summary("Excess Minutes", sum(x.excess_minutes or 0 for x in data), "Red")]

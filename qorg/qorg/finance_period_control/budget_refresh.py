import frappe

PROJECTION_METHOD = "qorg.qorg.finance_period_control.projection.calculate_budget_line_projection"


def _job_id(budget_line, budget_period=None, posting_date=None):
    scope = budget_period or posting_date or "current"
    return f"budget-projection:{budget_line}:{scope}"


def refresh_from_gl(doc, method=None):
    """Queue projection refresh after a GL row with a Budget Line is committed."""
    if frappe.flags.in_migrate or not getattr(doc, "budget_line", None):
        return
    frappe.enqueue(
        PROJECTION_METHOD,
        queue="short",
        budget_line=doc.budget_line,
        posting_date=getattr(doc, "posting_date", None),
        budget_period=getattr(doc, "budget_period", None),
        persist=True,
        enqueue_after_commit=True,
        job_id=_job_id(doc.budget_line, getattr(doc, "budget_period", None), getattr(doc, "posting_date", None)),
    )


def refresh_all(page_length=500):
    """Queue every leaf Budget Line in pages; no permanent first-500 ceiling."""
    start = 0
    while True:
        names = frappe.get_all(
            "Budget Line",
            filters={"is_group": 0},
            pluck="name",
            order_by="name asc",
            start=start,
            page_length=page_length,
        )
        if not names:
            break
        for name in names:
            frappe.enqueue(
                PROJECTION_METHOD,
                queue="short",
                budget_line=name,
                persist=True,
                job_id=_job_id(name),
            )
        start += len(names)

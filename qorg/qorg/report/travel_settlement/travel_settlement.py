from qorg.qorg.report.travel_finance.travel_finance import execute as finance_execute

def execute(filters=None):
    filters = dict(filters or {})
    if filters.get("status") and not filters.get("settlement_status"):
        filters["settlement_status"] = filters.pop("status")
    filters.setdefault("view", "Finance")
    return finance_execute(filters)

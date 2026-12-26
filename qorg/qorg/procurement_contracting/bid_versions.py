"""Resolve the effective submitted bid without treating a draft revision as a replacement."""
from collections import defaultdict

ACTIVE = frozenset({"Submitted", "Opened", "Under Evaluation", "Accepted"})
TERMINAL = frozenset({"Withdrawn", "Disqualified", "Late", "Superseded"})


def effective_submissions(rows):
    """One submitted leaf per supplier. Ambiguous histories must be reviewed."""
    groups = defaultdict(list)
    for row in rows:
        if int(row.get("docstatus") or 0) == 1:
            groups[row.get("supplier")].append(row)
    result = []
    for supplier, versions in groups.items():
        if not supplier:
            raise ValueError("A submitted bid has no Supplier.")
        indexed = {r["name"]: r for r in versions}
        replaced = set()
        for row in versions:
            previous = row.get("supersedes_submission")
            if previous:
                if previous not in indexed or previous == row["name"]:
                    raise ValueError("Invalid submitted bid revision chain; review the bid history.")
                if previous in replaced:
                    raise ValueError("More than one submitted revision replaces the same bid.")
                replaced.add(previous)
        leaves = [r for r in versions if r["name"] not in replaced]
        if len(leaves) != 1:
            raise ValueError("Multiple or cyclic submitted bids for a supplier; review the bid history.")
        leaf = leaves[0]
        # Detect a disconnected cycle, even when there is one legitimate leaf.
        seen = set()
        cursor = leaf
        while cursor:
            if cursor["name"] in seen:
                raise ValueError("Cyclic bid history.")
            seen.add(cursor["name"])
            cursor = indexed.get(cursor.get("supersedes_submission"))
        if seen != set(indexed):
            raise ValueError("Disconnected bid history.")
        status = leaf.get("submission_status")
        if status not in ACTIVE | TERMINAL:
            raise ValueError("Submitted bid has an inconsistent business status; review the bid history.")
        if status in ACTIVE:
            result.append(leaf)
    return sorted(result, key=lambda row: row["name"])


def load_effective(process_name):
    import frappe
    from frappe import _
    rows = frappe.get_all("Procurement Submission", filters={"procurement_process": process_name,
                         "docstatus": 1}, fields=["name", "supplier", "docstatus",
                         "submission_status", "supersedes_submission"])
    try:
        return effective_submissions(rows)
    except ValueError as exc:
        frappe.throw(_(str(exc)))

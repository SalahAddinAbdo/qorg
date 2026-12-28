"""Rebuild only invalid Budget Line indexes; never rewrite financial values."""
import frappe
from frappe import _


FIELDS = ("name", "project", "is_group", "parent_budget_line", "old_parent", "lft", "rgt")


def validate_hierarchy(rows):
    by_name = {row.name: row for row in rows}
    roots = set()
    for row in rows:
        if not row.project:
            frappe.throw(_("Budget Line {0} has no Project. Correct the hierarchy before rebuilding.").format(row.name))
        if not row.parent_budget_line:
            if not row.is_group or row.project in roots:
                frappe.throw(_("Project {0} must have exactly one group root in the Budget Line tree.").format(row.project))
            roots.add(row.project)
        else:
            parent = by_name.get(row.parent_budget_line)
            if not parent or not parent.is_group or parent.project != row.project:
                frappe.throw(_("Budget Line {0} has an invalid parent. Correct the hierarchy before rebuilding.").format(row.name))

    complete = set()
    for row in rows:
        path = set()
        name = row.name
        while name and name not in complete:
            if name in path:
                frappe.throw(_("Budget Line hierarchy contains a cycle. Correct the hierarchy before rebuilding."))
            path.add(name)
            name = by_name[name].parent_budget_line
        complete.update(path)


def indexes_valid(rows):
    bounds = set()
    stack = []
    for row in sorted(rows, key=lambda row: row.lft or 0):
        left, right = row.lft or 0, row.rgt or 0
        if left <= 0 or right <= left or left in bounds or right in bounds:
            return False
        bounds.update((left, right))
        while stack and stack[-1].rgt < left:
            stack.pop()
        if (stack[-1].name if stack else None) != (row.parent_budget_line or None):
            return False
        if stack and right >= stack[-1].rgt:
            return False
        stack.append(row)
    return True


def execute():
    if not frappe.db.exists("DocType", "Budget Line"):
        return
    rows = frappe.get_all("Budget Line", fields=FIELDS, limit_page_length=0)
    if not rows:
        return
    validate_hierarchy(rows)
    if not indexes_valid(rows):
        from frappe.utils.nestedset import rebuild_tree
        rebuild_tree("Budget Line")
        rows = frappe.get_all("Budget Line", fields=FIELDS, limit_page_length=0)
        if not indexes_valid(rows):
            frappe.throw(_("Budget Line nested-set rebuild did not produce a valid hierarchy."))
    # The old-parent pointer is used by native update_nsm to detect reparenting.
    for row in rows:
        if (row.old_parent or "") != (row.parent_budget_line or ""):
            frappe.db.set_value("Budget Line", row.name, "old_parent", row.parent_budget_line or "",
                                update_modified=False)

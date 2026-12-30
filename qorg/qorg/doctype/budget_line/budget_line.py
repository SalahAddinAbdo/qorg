from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt
from frappe.utils.nestedset import NestedSet


from qorg.qorg.project_management.services.project_reconciliation import reconcile_document_projects, reconcile_deleted_document, reconcile_project
from qorg.qorg.finance_budget_grants.currency import company_currency, convert_between, currency_precision, quantize

def sync_budget_line_currency(doc):
    if not doc.project:
        doc.donor_currency=None;doc.donor_amount=0;doc.base_currency=None;doc.base_amount=0;doc.exchange_rate=0;doc.exchange_rate_date=None;doc.exchange_rate_source=None
        return
    company=frappe.db.get_value("Project",doc.project,"company")
    doc.base_currency=company_currency(company)
    source_currency=doc.currency or doc.base_currency
    doc.base_amount,result=convert_between(doc.line_cost,source_currency,doc.base_currency,frappe.utils.nowdate())
    doc.exchange_rate=result.rate;doc.exchange_rate_date=result.rate_date;doc.exchange_rate_source=result.source
    if getattr(doc,"funding_agreement",None):
        ag=frappe.db.get_value("Funding Agreement",doc.funding_agreement,["agreement_currency","exchange_rate_type","exchange_rate","manual_rate_approval_reference","exchange_rate_source","exchange_rate_date"],as_dict=True)
        if ag:
            doc.donor_currency=ag.agreement_currency
            if doc.donor_currency==source_currency: doc.donor_amount=doc.line_cost
            else:
                # Agreement exchange rate is stored donor-to-base. Convert the
                # approved base amount back to donor currency without changing line_cost.
                _,donor_to_base=convert_between(1,doc.donor_currency,doc.base_currency,ag.exchange_rate_date,ag.exchange_rate_type,ag.exchange_rate,ag.manual_rate_approval_reference,ag.exchange_rate_source)
                doc.donor_amount=quantize(doc.base_amount/(donor_to_base.rate or 1),currency_precision(doc.donor_currency,company))
        else: doc.donor_currency=None;doc.donor_amount=0
    else:
        doc.donor_currency=source_currency;doc.donor_amount=doc.line_cost

class BudgetLine(NestedSet):
    nsm_parent_field = "parent_budget_line"

    def autoname(self):
        self._validate_project()
        self._set_new_code_and_sequence()
        self._normalize_and_validate_code()

        if self.is_group and not self.parent_budget_line:
            self.name = self.project
        else:
            self.name = f"{self.project}-{self.budget_line}"

        if len(self.name) > 140:
            frappe.throw(_("The generated Budget Line ID exceeds 140 characters."))

        if frappe.db.exists(self.doctype, self.name):
            frappe.throw(_("Budget Line ID {0} already exists.").format(frappe.bold(self.name)))

    def before_insert(self):
        self._validate_project()

    def validate(self):
        self._sync_period_allocations()
        sync_budget_line_currency(self)
        self._validate_project()
        self._validate_parent()
        self._validate_single_root()
        self._normalize_and_validate_code()
        self._validate_status_and_amount()
        if self.meta.has_field("current_approved_amount"):
            self.current_approved_amount = flt(self.line_cost)
        self._protect_locked_values()
        self._set_lock_state()

    def _sync_period_allocations(self):
        if self.is_group:
            self.allocation_total = 0
            return
        total = 0
        seen = set()
        for row in self.get("period_allocations") or []:
            if not row.budget_period:
                frappe.throw(_("Budget Period is required on every allocation row."))
            if row.budget_period in seen:
                frappe.throw(_("Budget Period {0} is duplicated.").format(row.budget_period))
            seen.add(row.budget_period)
            if flt(row.allocated_amount) < 0:
                frappe.throw(_("Period allocation cannot be negative."))
            period = frappe.db.get_value("Budget Period", row.budget_period, ["company","from_date","to_date"], as_dict=True)
            company = frappe.db.get_value("Project", self.project, "company")
            if not period or period.company != company:
                frappe.throw(_("Budget Period {0} does not belong to the Project company.").format(row.budget_period))
            row.currency = self.currency
            row.effective_from = period.from_date
            row.effective_to = period.to_date
            total += flt(row.allocated_amount)
        self.allocation_total = total
        self.line_cost = total

    def on_update(self):
        # Preserve native nested-set indexes and prevent conversion of a
        # parent into a leaf while children exist.
        super().on_update()
        self._rollup_project_groups()
        if self.is_group:
            self.line_cost = flt(frappe.db.get_value(self.doctype, self.name, "line_cost"))
        reconcile_document_projects(self)

    def on_trash(self):
        if self.is_group and frappe.db.exists(self.doctype, {"parent_budget_line": self.name}):
            frappe.throw(_("A group Budget Line cannot be deleted while it has child Budget Lines."))
        super().on_trash()

    def after_delete(self):
        self._rollup_project_groups()
        reconcile_deleted_document(self)

    def _validate_project(self):
        if not self.project:
            frappe.throw(_("Project is required."))

    def _validate_single_root(self):
        if self.is_group and not self.parent_budget_line:
            filters = {"project": self.project, "is_group": 1, "parent_budget_line": ["is", "not set"]}
            if self.name:
                filters["name"] = ["!=", self.name]
            if frappe.db.exists(self.doctype, filters):
                frappe.throw(_("Only one root Budget Line is allowed for each Project."))
        elif not self.parent_budget_line:
            frappe.throw(_("Every Budget Line except the Project root must have a Parent Budget Line."))

    def _validate_parent(self):
        if not self.parent_budget_line:
            return
        parent = frappe.db.get_value(self.doctype, self.parent_budget_line,
            ["project", "is_group", "status", "parent_budget_line", "budget_line", "currency"], as_dict=True)
        if not parent:
            frappe.throw(_("Parent Budget Line was not found."))
        if parent.project != self.project:
            frappe.throw(_("Parent Budget Line must belong to the selected Project."))
        if not parent.is_group:
            frappe.throw(_("Parent Budget Line must be a group."))
        if parent.status == "Inactive":
            frappe.throw(_("Inactive Budget Lines cannot be selected as parents."))
        if parent.currency and self.currency and parent.currency != self.currency:
            frappe.throw(_("Budget Line currency must match the parent currency."))

    def _set_new_code_and_sequence(self):
        is_root = self.is_group and not self.parent_budget_line
        if is_root:
            self.sequence = 0
            self.use_custom_code = 0
            self.budget_line = self.project
            return

        if not self.parent_budget_line:
            return

        parent = frappe.db.get_value(
            self.doctype,
            self.parent_budget_line,
            ["parent_budget_line", "budget_line", "currency"],
            as_dict=True,
        )
        if not parent:
            frappe.throw(_("Parent Budget Line was not found."))

        siblings = frappe.get_all(
            self.doctype,
            filters={
                "project": self.project,
                "parent_budget_line": self.parent_budget_line,
            },
            pluck="sequence",
            order_by="sequence desc",
            limit=1,
        )
        self.sequence = int((siblings[0] if siblings else 0) or 0) + 1

        if not self.currency:
            self.currency = parent.currency

        if self.use_custom_code:
            self.budget_line = str(self.budget_line or "").strip()
            if not self.budget_line:
                frappe.throw(_("Budget Line Code is required when Use Donor Code is enabled."))
            return

        if not parent.parent_budget_line:
            self.budget_line = self._alphabetic_sequence(self.sequence)
        else:
            self.budget_line = f"{parent.budget_line}.{self.sequence}"

    @staticmethod
    def _alphabetic_sequence(number):
        number = int(number or 0)
        if number < 1:
            return ""
        letters = []
        while number:
            number, remainder = divmod(number - 1, 26)
            letters.append(chr(65 + remainder))
        return "".join(reversed(letters))

    def _normalize_and_validate_code(self):
        self.budget_line = str(self.budget_line or "").strip()
        if not self.budget_line:
            frappe.throw(_("Budget Line Code is required."))

        filters = {
            "project": self.project,
            "budget_line": self.budget_line,
        }
        if self.name:
            filters["name"] = ["!=", self.name]
        if frappe.db.exists(self.doctype, filters):
            frappe.throw(
                _("Budget Line Code {0} already exists in Project {1}.").format(
                    frappe.bold(self.budget_line), frappe.bold(self.project)
                )
            )

    def _validate_status_and_amount(self):
        if self.status == "Inactive" and self.is_group and frappe.db.exists(self.doctype,
            {"parent_budget_line": self.name, "status": ["!=", "Inactive"]}):
            frappe.throw(_("A group with active child Budget Lines cannot be made Inactive."))
        if flt(self.line_cost) < 0:
            frappe.throw(_("Approved Budget Amount cannot be negative."))
        old_status = self.get_db_value("status") if not self.is_new() else None
        if self.status == "Approved" and old_status != "Approved" and not self.is_group:
            self.original_approved_amount = flt(self.line_cost)

    def _protect_locked_values(self):
        if self.is_new() or not self.get_db_value("budget_line_locked"):
            return
        old = frappe.db.get_value(self.doctype, self.name,
            ["project", "parent_budget_line", "budget_line", "currency", "line_cost", "name1", "status"], as_dict=True)
        if not old:
            return
        changed = [f for f in old if str(old.get(f) or "") != str(self.get(f) or "")]
        if changed and not self._has_active_change_request():
            frappe.throw(_("This approved Budget Line is locked. Use an active Project Change Request."))

    def _has_active_change_request(self):
        if not self.latest_change_request or not frappe.db.exists("DocType", "Project Change Request"):
            return False
        request = frappe.db.get_value("Project Change Request", self.latest_change_request,
            ["docstatus", "implementation_status"], as_dict=True)
        if not request or request.docstatus != 1 or request.implementation_status != "In Progress":
            return False
        if not frappe.db.exists("DocType", "Project Change Affected Item"):
            return False
        return bool(frappe.db.exists("Project Change Affected Item", {
            "parent": self.latest_change_request, "parenttype": "Project Change Request",
            "reference_doctype": self.doctype, "reference_document": self.name,
            "implementation_status": ["in", ["Not Started", "In Progress"]]}))

    def _set_lock_state(self):
        if self.status in ("Approved", "Inactive"):
            self.budget_line_locked = 0 if self._has_active_change_request() else 1
        else:
            self.budget_line_locked = 0

    def _rollup_project_groups(self):
        """Recalculate every group in the Project from the leaves up to the root."""
        if not self.project:
            return

        rows = frappe.get_all(
            self.doctype,
            filters={"project": self.project},
            fields=["name", "parent_budget_line", "is_group", "status", "line_cost"],
            limit_page_length=0,
        )
        if not rows:
            return

        rows_by_name = {row.name: row for row in rows}
        children_by_parent = {}
        for row in rows:
            parent = row.parent_budget_line or ""
            children_by_parent.setdefault(parent, []).append(row)

        totals = {}
        visiting = set()

        def calculate(node_name):
            if node_name in totals:
                return totals[node_name]
            if node_name in visiting:
                frappe.throw(_("A cycle was detected in the Budget Line hierarchy."))

            visiting.add(node_name)
            total = 0.0
            for child in children_by_parent.get(node_name, []):
                if child.status != "Approved":
                    continue
                if child.is_group:
                    total += calculate(child.name)
                else:
                    total += flt(child.line_cost)
            visiting.remove(node_name)
            totals[node_name] = total
            return total

        for row in rows:
            if row.is_group:
                calculate(row.name)

        for name, total in totals.items():
            current = flt(rows_by_name[name].line_cost)
            if current != flt(total):
                frappe.db.set_value(
                    self.doctype,
                    name,
                    "line_cost",
                    total,
                    update_modified=False,
                )

    def on_cancel(self):
        reconcile_document_projects(self)

    def on_update_after_submit(self):
        reconcile_document_projects(self)

# Period allocation validation is also registered in hooks; this import is intentionally avoided here to preserve the existing controller.

@frappe.whitelist()
def get_budget_line_tree_children(doctype="Budget Line", parent="", project=None, is_root=False, **filters):
    """Return permission-checked nodes without carrying a previous project's root."""
    if doctype != "Budget Line":
        frappe.throw(_("Invalid Budget Line tree DocType."))
    # The framework may retain its initial root_value after the user changes
    # the project filter. A selected project's canonical root is its Project ID.
    if frappe.sbool(is_root):
        parent = project or ""
    conditions = {"docstatus": ["<", 2]}
    if project:
        conditions["project"] = project
    conditions["parent_budget_line"] = parent or ["is", "not set"]
    return frappe.get_list(
        "Budget Line",
        filters=conditions,
        fields=["name as value", "name1 as title", "is_group as expandable", "project"],
        order_by="name asc",
        limit_page_length=0,
    )


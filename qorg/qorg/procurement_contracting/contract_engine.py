import frappe
from frappe import _
from frappe.utils import flt, getdate

PROCUREMENT_CATEGORIES = {"Procurement", "Supply", "Service", "Works", "Consultancy", "Framework Agreement"}


def validate_contract(doc, method=None):
    """Validate procurement capabilities hosted directly on the unified Contract."""
    category = doc.get("qorg_category")
    if category not in PROCUREMENT_CATEGORIES:
        return
    for field in ("qorg_contract_value", "qorg_ceiling_amount", "qorg_invoiced_amount"):
        if flt(doc.get(field)) < 0:
            frappe.throw(_("Contract monetary values cannot be negative."))
    for field in ("qorg_advance_payment_percent", "qorg_retention_percent"):
        if not 0 <= flt(doc.get(field)) <= 100:
            frappe.throw(_("Contract percentages must be between 0 and 100."))
    calculate_contract_financials(doc)
    if doc.start_date and doc.end_date and getdate(doc.end_date) < getdate(doc.start_date):
        frappe.throw(_("Contract end date cannot precede the start date."))
    if flt(doc.qorg_ceiling_amount) and flt(doc.qorg_contract_value) > flt(doc.qorg_ceiling_amount):
        frappe.throw(_("Contract value cannot exceed the ceiling amount."))
    milestones = doc.get("qorg_milestones") or []
    if any(not 0 <= flt(r.percentage) <= 100 or flt(r.amount) < 0 for r in milestones):
        frappe.throw(_("Milestone percentages and amounts must be non-negative and percentages cannot exceed 100."))
    total_percent = sum(flt(r.percentage) for r in milestones)
    if total_percent and abs(total_percent - 100) > 0.0001:
        frappe.throw(_("Contract milestone percentages must total exactly 100%. Current total: {0}%").format(total_percent))
    total_amount = sum(flt(r.amount) for r in milestones)
    if total_amount and abs(total_amount - flt(doc.qorg_contract_value)) > 0.01:
        frappe.throw(_("Contract milestone amounts must equal the contract value."))



def validate_framework_origin(doc):
    """Only activate an agreement against a completed, submitted procurement."""
    if not doc.get("procurement_process"):
        frappe.throw(_("Select a completed Procurement Process."))
    # Serialize the activation with process changes, rather than trusting a
    # previously fetched status from the browser.
    frappe.db.get_value("Procurement Process", doc.procurement_process, "name", for_update=True)
    process = frappe.get_doc("Procurement Process", doc.procurement_process)
    if process.docstatus != 1 or process.status != "Closed":
        frappe.throw(_("Submit and close the Procurement Process before activating its Framework Agreement."))
    if doc.company != process.company or doc.currency != process.currency:
        frappe.throw(_("Framework Agreement company and currency must match the Procurement Process."))
    if process.get("project") and doc.get("project") != process.project:
        frappe.throw(_("Framework Agreement project must match the Procurement Process."))
    if doc.get("project") and frappe.db.get_value("Project", doc.project, "company") != doc.company:
        frappe.throw(_("Framework Agreement Project must belong to the selected Company."))

def framework_consumption(agreement, exclude=None, supplier=None):
    # Locking read: a concurrent submission cannot spend the same ceiling.
    rows = frappe.db.sql(
        """select amount from `tabFramework Call Off`
        where framework_agreement=%s and docstatus=1 and name!=%s
        and (%s is null or supplier=%s) for update""",
        (agreement, exclude or "", supplier, supplier),
    )
    return sum(flt(row[0]) for row in rows)


def lock_framework(name):
    if not frappe.db.get_value("Framework Agreement", name, "name", for_update=True):
        frappe.throw(_("Framework Agreement does not exist."))
    return frappe.get_doc("Framework Agreement", name)


def validate_framework_call_off(doc, method=None):
    agreement = lock_framework(doc.framework_agreement)
    if agreement.docstatus != 1 or agreement.status != "Active":
        frappe.throw(_("Framework Agreement must be submitted and active."))
    if doc.company != agreement.company or doc.currency != agreement.currency:
        frappe.throw(_("Call-off company and currency must match the agreement."))
    if agreement.project and doc.project != agreement.project:
        frappe.throw(_("Call-off project must match the agreement."))
    if getdate(doc.call_off_date) < getdate(agreement.valid_from) or getdate(doc.call_off_date) > getdate(agreement.valid_to):
        frappe.throw(_("Call-off date is outside the Framework Agreement validity period."))
    if doc.get("project") and frappe.db.get_value("Project", doc.project, "company") != doc.company:
        frappe.throw(_("Call-off Project must belong to the selected Company."))
    if doc.get("material_request"):
        request = frappe.get_doc("Material Request", doc.material_request)
        if request.company != doc.company or request.material_request_type != "Purchase":
            frappe.throw(_("The linked Material Request must be a purchase request for the call-off company."))
        if request.docstatus == 2 or request.status == "Stopped" or (doc.docstatus == 1 and request.docstatus != 1):
            frappe.throw(_("A submitted call-off requires a submitted, non-stopped Material Request."))
        # A multi-project request may support a project-specific call-off,
        # but a request explicitly scoped entirely to another project may not.
        if doc.get("project"):
            from .request_scope import material_request_header_project, material_request_row_project
            projects = {material_request_row_project(request, row)
                        for row in request.get("items") or []} - {None, ""}
            if not projects and material_request_header_project(request):
                projects.add(material_request_header_project(request))
            if projects and doc.project not in projects:
                frappe.throw(_("The linked Material Request has no items for the call-off Project."))
    supplier_rows = {r.supplier: r for r in agreement.suppliers if r.active}
    if doc.supplier not in supplier_rows:
        frappe.throw(_("Supplier is not active in the selected Framework Agreement."))
    remaining = flt(agreement.total_ceiling) - framework_consumption(agreement.name, doc.name)
    if flt(doc.amount) <= 0:
        frappe.throw(_("Call-off amount must be positive."))
    if flt(doc.amount) - remaining > 0.000001:
        frappe.throw(_("Call-off amount exceeds the remaining agreement ceiling of {0}.").format(remaining))
    supplier_ceiling = flt(supplier_rows[doc.supplier].ceiling_amount)
    if supplier_ceiling > 0 and flt(doc.amount) + framework_consumption(agreement.name, doc.name, doc.supplier) - supplier_ceiling > 0.000001:
        frappe.throw(_("Call-off amount exceeds the supplier-specific ceiling."))
    doc.validation_summary = _("Validated against agreement validity, supplier eligibility and remaining ceiling.")


def refresh_framework_consumption(doc, method=None):
    agreement = lock_framework(doc.framework_agreement)
    consumed = framework_consumption(doc.framework_agreement)
    frappe.db.set_value("Framework Agreement", doc.framework_agreement, "consumed_amount", consumed)
    for row in agreement.suppliers:
        frappe.db.set_value("Framework Supplier", row.name, "consumed_amount", framework_consumption(agreement.name, supplier=row.supplier), update_modified=False)


def calculate_contract_financials(doc):
    doc.qorg_advance_payment_amount = flt(doc.qorg_contract_value) * flt(doc.qorg_advance_payment_percent) / 100
    doc.qorg_retention_amount = flt(doc.qorg_contract_value) * flt(doc.qorg_retention_percent) / 100
    doc.qorg_remaining_contract_value = flt(doc.qorg_contract_value) - flt(doc.qorg_invoiced_amount)
    if doc.qorg_remaining_contract_value < -0.01:
        frappe.throw(_("Invoiced amount cannot exceed the contract value."))


def validate_acceptance(doc, method=None):
    if flt(doc.completion_percent) < 0 or flt(doc.completion_percent) > 100:
        frappe.throw(_("Completion percentage must be between 0 and 100."))
    if any(flt(doc.get(field)) < 0 for field in ("accepted_amount", "advance_recovery_amount", "retention_amount")):
        frappe.throw(_("Acceptance amounts cannot be negative."))
    if not 0 <= flt(doc.retention_percent) <= 100:
        frappe.throw(_("Retention percentage must be between 0 and 100."))
    if doc.accepted and flt(doc.accepted_amount) <= 0:
        frappe.throw(_("Accepted amount must be positive for an approved acceptance."))
    doc.eligible_invoice_amount = flt(doc.accepted_amount) if doc.accepted else 0
    doc.net_payable_amount = flt(doc.accepted_amount) - flt(doc.advance_recovery_amount) - flt(doc.retention_amount)
    if doc.net_payable_amount < 0:
        frappe.throw(_("Net payable amount cannot be negative."))

import frappe
from frappe import _
from frappe.model.document import Document

MATERIAL_FIELDS = {"warning_threshold", "critical_threshold", "include_open_commitments", "use_account_rules", "account_rule_mode", "account_rules"}

class BudgetControlSettings(Document):
    def validate(self):
        warning=float(self.warning_threshold or 0); critical=float(self.critical_threshold or 0)
        if not 0 < warning <= 100: frappe.throw(_("Warning Threshold must be greater than 0 and not exceed 100."))
        if not 0 < critical <= 100: frappe.throw(_("Critical Threshold must be greater than 0 and not exceed 100."))
        if warning >= critical: frappe.throw(_("Warning Threshold must be lower than Critical Threshold."))
        cooldown=int(self.alert_cooldown_hours or 0); increase=float(self.minimum_increase or 0)
        if cooldown < 0: frappe.throw(_("Alert Cooldown Hours cannot be negative."))
        if not 0 <= increase <= 100: frappe.throw(_("Minimum Increase for Repeat Alert must be between 0 and 100."))
        if self.enable_utilization_alerts:
            self._validate_recipients()
        if self.use_account_rules and self.account_rule_mode == "Replace Recognition Basis" and not any(row.action == "Include" for row in self.account_rules or []):
            frappe.throw(_("Replace Recognition Basis requires at least one Include account rule."))
        self._validate_account_rules()

    def _validate_recipients(self):
        roles=[x.strip() for x in (self.recipient_roles or "").splitlines() if x.strip()]
        users=[x.strip() for x in (self.additional_recipients or "").replace(",","\n").replace(";","\n").splitlines() if x.strip()]
        if not roles and not users: frappe.throw(_("At least one valid recipient role or additional recipient is required when utilization notifications are enabled."))
        invalid_roles=[x for x in sorted(set(roles)) if not frappe.db.exists("Role",x)]
        invalid_users=[x for x in sorted(set(users)) if not frappe.db.get_value("User",x,"enabled")]
        if invalid_roles: frappe.throw(_("Unknown recipient roles: {0}").format(", ".join(invalid_roles)))
        if invalid_users: frappe.throw(_("Unknown or disabled additional recipients: {0}").format(", ".join(invalid_users)))
        self.recipient_roles="\n".join(dict.fromkeys(roles)); self.additional_recipients="\n".join(dict.fromkeys(users))

    def _validate_account_rules(self):
        seen=set()
        for row in self.account_rules or []:
            if row.effective_from and row.effective_to and row.effective_to < row.effective_from: frappe.throw(_("Effective To cannot precede Effective From in account rules."))
            if int(row.priority or 0) < 0 or int(row.priority or 0) > 999: frappe.throw(_("Account rule priority must be between 0 and 999."))
            values=frappe.db.get_value("Account",row.account,["company","is_group","disabled"],as_dict=True)
            if not values: frappe.throw(_("Account {0} does not exist.").format(row.account))
            if values.company != row.company: frappe.throw(_("Account {0} does not belong to Company {1}.").format(row.account,row.company))
            if values.disabled: frappe.throw(_("Disabled Account {0} cannot be used in a budget actual rule.").format(row.account))
            if values.is_group and not row.include_descendants: frappe.throw(_("Include Descendants is required for group Account {0}.").format(row.account))
            key=(row.company,row.account,row.action,row.recognition_type,int(row.include_descendants or 0),row.effective_from,row.effective_to,int(row.priority or 0))
            if key in seen: frappe.throw(_("Duplicate Budget Actual Account Rule for account {0}.").format(row.account))
            seen.add(key)

    def on_update(self):
        previous=self.get_doc_before_save()
        if not previous or any(self.get(f)!=previous.get(f) for f in MATERIAL_FIELDS):
            # Mark the affected lines Pending in the settings transaction.
            # budget_refresh.refresh_all remains the daily recovery path.
            from qorg.qorg.finance_period_control.budget_refresh import mark_lines, _ready
            if _ready():
                mark_lines(frappe.get_all("Budget Line",filters={"is_group":0},pluck="name"))

from __future__ import annotations

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


def _key(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "_", (value or "").strip().lower()).strip("_")
    return value or "journey"


class DocumentJourney(Document):
    """Advisory journey definition.

    Journey definitions monitor expected records and progress. They never grant,
    revoke, or block normal Frappe document access and navigation.
    """

    def before_naming(self):
        # field:journey_key is evaluated before before_validate on insert.
        # Generate a stable unique key for both the form and API callers.
        if not self.journey_key:
            self.journey_key = _key(self.label)
        if self.definition_source != "Built-in":
            self.journey_key = self._available_key(_key(self.journey_key))

    def before_validate(self):
        self.guidance_only = 1
        self.priority = cint(self.priority) or 100
        self.version = cint(self.version) or 1
        self.definition_source = self.definition_source or "Customer"
        self.configuration_status = self.configuration_status or "Draft"
        if not self.journey_key:
            self.journey_key = _key(self.label)
        if self.is_new() and self.definition_source != "Built-in":
            self.journey_key = self._available_key(_key(self.journey_key))
        self._normalise_stages()
        if cint(self.auto_build_transitions):
            self._build_linear_transitions()

    def validate(self):
        self._protect_builtin_definition()
        self._validate_default_route()
        from qorg.qorg.experience.journey_applicability import validate_applicability_rules
        validate_applicability_rules(self)
        report = build_validation_report(self)
        if not report["valid"]:
            frappe.throw("<br>".join(report["messages"]), title=_("Journey configuration needs attention"))
        if self.configuration_status == "Draft":
            self.configuration_status = "Validated"

    def _available_key(self, base):
        candidate = base
        index = 2
        while frappe.db.exists("Document Journey", candidate) and candidate != self.name:
            candidate = f"{base}_{index}"
            index += 1
        return candidate

    def _normalise_stages(self):
        used = set()
        counters = {}
        for index, row in enumerate(self.stages or [], 1):
            counters[row.document_type] = counters.get(row.document_type, 0) + 1
            base = _key(row.stage_key or row.document_type or row.label)
            original = base
            suffix = 2
            while base in used:
                base = f"{original}_{suffix}"
                suffix += 1
            row.stage_key = base
            used.add(base)
            row.label = row.label or row.document_type
            row.sequence = index * 10
            row.enabled = 1 if row.enabled is None else row.enabled
            row.required_stage = 1 if row.required_stage is None else row.required_stage
            row.completion_policy = row.completion_policy or self._default_completion_policy(row.document_type)
            row.stage_type = row.stage_type or ("Custom" if self.definition_source == "Customer" else "Standard")

    @staticmethod
    def _default_completion_policy(doctype):
        if not doctype or not frappe.db.exists("DocType", doctype):
            return "Any Linked Document"
        return "Submitted Document" if cint(frappe.get_meta(doctype).is_submittable) else "Saved Document"

    def _build_linear_transitions(self):
        enabled = [row for row in (self.stages or []) if row.enabled]
        self.set("transitions", [])
        for current, following in zip(enabled, enabled[1:]):
            self.append("transitions", {
                "from_stage": current.stage_key,
                "to_stage": following.stage_key,
                "transition_type": "Next",
                "priority": 100,
                "enabled": 1,
            })

    def _validate_default_route(self):
        if not cint(self.is_default) or not cint(self.enabled) or self.configuration_status == "Retired" or not self.reference_document_type:
            return
        filters = {
            "reference_document_type": self.reference_document_type,
            "is_default": 1,
            "enabled": 1,
            "name": ["!=", self.name or ""],
        }
        if self.company:
            filters["company"] = self.company
        else:
            filters["company"] = ["is", "not set"]
        if frappe.db.exists("Document Journey", filters):
            frappe.throw(_("Only one enabled default journey is allowed for the same starting document type and company."))

    def _protect_builtin_definition(self):
        if self.is_new() or self.definition_source != "Built-in" or getattr(self.flags, "qorg_allow_builtin_update", False):
            return
        previous = self.get_doc_before_save()
        if not previous:
            return
        protected = ("label", "reference_document_type", "journey_type", "company", "stages", "transitions", "provider", "reconnect_policy", "applicability_mode", "applicability_rules")
        if any(self.get(field) != previous.get(field) for field in protected):
            frappe.throw(_("Built-in journeys are protected. Use Duplicate as Custom Route to make customer changes."))


def build_validation_report(doc):
    messages = []
    all_stages = list(doc.stages or [])
    stages = [row for row in all_stages if row.enabled]
    keys = [row.stage_key for row in all_stages]
    if not stages:
        messages.append(_("Add at least one enabled stage."))
    if stages and stages[0].document_type != doc.reference_document_type:
        messages.append(_("The first enabled stage must be the starting document type."))
    if len(keys) != len(set(keys)):
        messages.append(_("Stage keys must be unique."))
    for row in stages:
        if not row.document_type or not frappe.db.exists("DocType", row.document_type):
            messages.append(_("Stage {0} must reference an existing document type.").format(row.label or row.stage_key))
    allowed = set(keys)
    if any(row.enabled and row.completion_policy == "Provider Result" for row in (doc.stages or [])) and not doc.provider:
        messages.append(_("Select a Special Evidence Provider when any stage uses Provider Result."))
    for row in (doc.transitions or []):
        if not row.enabled:
            continue
        if row.from_stage not in allowed or row.to_stage not in allowed:
            messages.append(_("Every route connection must use stages from this journey."))
        if row.from_stage == row.to_stage:
            messages.append(_("A stage cannot connect to itself."))
        if row.transition_type == "Branch" and not row.branch_key:
            messages.append(_("Branch connections require a Branch Label."))
        if row.transition_type in {"Parallel", "Join"} and not row.parallel_group:
            messages.append(_("Parallel and Join connections require a Parallel Group."))
        if row.transition_type == "Join" and not row.join_policy:
            messages.append(_("Join connections require a Join Policy."))
    from qorg.qorg.experience.journey_governance import validate_definition
    from qorg.qorg.experience.journey_configuration import validate_condition, SUPPORTED_PROVIDER_METHODS
    graph = validate_definition({"stages":[{"key":row.stage_key} for row in all_stages],
                                 "transitions":[row.as_dict() for row in doc.transitions if row.enabled]})
    messages.extend(_(issue["message"]) for issue in graph["issues"])
    for row in (*all_stages,*(doc.transitions or [])):
        if row.enabled and row.get("condition"):
            try:
                validate_condition(row.condition,doc.reference_document_type)
            except ValueError as exc:
                messages.append(_(str(exc)))
    if doc.provider:
        provider = frappe.db.get_value("Journey Provider",doc.provider,["enabled","method"],as_dict=True)
        if not provider or not provider.get("enabled") or provider.get("method") not in SUPPORTED_PROVIDER_METHODS:
            messages.append(_("Select an enabled, supported special evidence provider."))
    return {"valid": not messages, "messages": list(dict.fromkeys(messages))}


@frappe.whitelist()
def validate_route(name):
    frappe.only_for("System Manager")
    return build_validation_report(frappe.get_doc("Document Journey", name))


@frappe.whitelist()
def preview_route(name):
    doc = frappe.get_doc("Document Journey", name)
    doc.check_permission("read")
    return {
        "guidance_only": True,
        "label": doc.label,
        "reconnect_policy": doc.reconnect_policy,
        "transitions": [{"from_stage":row.from_stage,"to_stage":row.to_stage,"type":row.transition_type,
                         "condition":row.get("condition")} for row in doc.transitions if row.enabled],
        "stages": [
            {"key": row.stage_key, "label": row.label, "document_type": row.document_type, "required": bool(row.required_stage), "completion_policy": row.completion_policy, "condition": row.get("condition")}
            for row in doc.stages if row.enabled
        ],
    }


@frappe.whitelist()
def duplicate_as_custom(name):
    frappe.only_for("System Manager")
    source = frappe.get_doc("Document Journey", name)
    if source.definition_source == "Built-in" and not source.allow_customer_override:
        frappe.throw(_("This journey cannot be copied as a customer route."))
    target = frappe.copy_doc(source)
    target.journey_key = None
    target.label = _("{0} - Custom").format(source.label)
    # A new route is a disabled copy, not a second active instance of the original policy.
    target.company = None
    # Copy the complete definition, including applicability and provider. The
    # copied route remains disabled until the administrator enables it.
    # Retain the route graph, conditions and stable stage keys when copying.
    target.auto_build_transitions = source.auto_build_transitions
    target.priority = 100
    for stage in target.stages or []:
        stage.name = None
        # Preserve stage keys referenced by the copied graph.
    target.definition_source = "Customer"
    target.configuration_status = "Draft"
    target.version = 1
    target.enabled = 0
    target.is_default = 0
    target.insert()
    return target.name

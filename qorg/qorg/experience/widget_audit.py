"""Read-only validation of persisted Widget Definitions and page bindings."""
from __future__ import annotations

import frappe


def binding_issues(declared, bindings):
    allowed = {part.strip() for part in (declared or "").split(",") if part.strip()}
    if not allowed:
        return []
    pages = {"my_work": "my-work-center", "work_content": "my-work-center",
             "executive": "executive-brief"}
    return ["Binding outside declared surfaces: " + binding for binding in sorted(bindings)
            if binding in pages and pages[binding] not in allowed]


@frappe.whitelist()
def audit_widget_definitions():
    if "System Manager" not in frappe.get_roles(frappe.session.user):
        frappe.throw(frappe._("System Manager role is required."), frappe.PermissionError)
    from qorg.qorg.experience.widget_source_contract import approved_provider
    from qorg.qorg.experience.widget_registry import BUILTINS
    from qorg.qorg.experience.attention import get_provider_registry
    from qorg.qorg.experience import attention_providers  # noqa: F401
    from qorg.qorg.experience.executive_brief import KPI_DEFINITIONS
    kpis = {row["key"]: row for row in KPI_DEFINITIONS}
    settings = frappe.get_single("Experience Settings")
    bindings = {}
    for prefix in ("my_work", "executive", "preview"):
        for row in settings.get(f"{prefix}_page_metrics") or []:
            if row.get("widget_definition") and row.get("enabled"):
                bindings.setdefault(row.get("widget_definition"), set()).add(prefix)
    for row in settings.get("my_work_content") or []:
        if row.get("widget_definition") and row.get("enabled"):
            bindings.setdefault(row.get("widget_definition"), set()).add("work_content")
    output = []
    for name in frappe.get_list("Widget Definition", pluck="name", limit_page_length=0):
        doc = frappe.get_doc("Widget Definition", name)
        issues = []
        source, kind, key = doc.get("data_source_type") or "Registered Provider", doc.get("widget_type"), doc.get("widget_key")
        method = doc.get("provider_method")
        expected = approved_provider(source, kind)
        if source == "Registered Provider":
            if doc.get("work_provider_key"):
                expected = "qorg.qorg.experience.attention.collect_attention"
                if doc.get("work_provider_key") not in get_provider_registry() or kind not in ("List", "Attention"):
                    issues.append("Invalid work provider")
            elif key in BUILTINS:
                expected = BUILTINS[key]["provider"]
            elif key in kpis:
                expected = "qorg.qorg.experience.executive_brief.get_executive_brief"
            else:
                issues.append("No supported registered page provider")
        if not expected or method != expected:
            issues.append("Provider does not match source and output type")
        surfaces = bindings.get(name, set())
        issues.extend(binding_issues(doc.get("surfaces"), surfaces))
        if "my_work" in surfaces and source == "Report":
            issues.append("Report cannot guarantee personal assignment scope")
        if "work_content" in surfaces and not doc.get("work_provider_key"):
            issues.append("Work Content requires a registered work provider")
        try:
            doc.validate()  # in-memory validation only; never save or invoke provider
            if source == "DocType":
                meta = frappe.get_meta(doc.get("metric_source_doctype"))
                for row in doc.get("source_filters") or []:
                    df = meta.get_field(row.get("fieldname"))
                    if (df and df.fieldtype == "Select" and row.get("value_source") == "Fixed Value"
                            and row.get("operator") in ("=", "!=")
                            and str(row.get("value") or "") not in (df.options or "").splitlines()):
                        issues.append("Fixed Select filter is not a valid option: " + row.get("fieldname"))
        except (frappe.ValidationError, frappe.PermissionError, frappe.DoesNotExistError, ValueError, TypeError) as exc:
            issues.append(str(exc))
        output.append({"name": name, "key": key, "enabled": bool(doc.get("enabled")),
                       "source": source, "type": kind, "bindings": sorted(surfaces), "issues": issues})
    from qorg.qorg.experience.widget_catalog import work_provider_records
    present = {row["key"] for row in output}
    missing = sorted(record["widget_key"] for record in work_provider_records()
                     if record["widget_key"] not in present)
    return {"missing_expected_definitions": missing, "total": len(output), "with_issues": sum(bool(row["issues"]) for row in output),
            "definitions": output, "write_performed": False}

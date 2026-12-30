from __future__ import annotations
from qorg.qorg.enterprise_foundation.settings_audit import audit_settings_consolidation
ERRORS={"missing_company_settings","duplicate_company_settings","invalid_company_links","legacy_setting_conflicts","budget_rule_conflicts","signature_scope_conflicts"}
WARNINGS={"disabled_company_settings","legacy_company_values","inactive_compatibility_values"}
def build_settings_reconciliation_report():
    raw=audit_settings_consolidation();items=[]
    for category,values in raw.items():
        if category in ("ok","missing_doctype") or not values:continue
        severity="Error" if category in ERRORS else ("Warning" if category in WARNINGS else "Information")
        for value in values:items.append({"severity":severity,"category":category,"details":value})
    if raw.get("missing_doctype"):
        items.append({"severity":"Error","category":"missing_doctype","details":"Company Feature Settings"})
    return {"ok":not any(x["severity"]=="Error" for x in items),"items":items,"raw":raw}

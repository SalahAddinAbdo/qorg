"""Read-only diagnostics for the disposable v16 CI site before migration."""


def inspect_child_dynamic_link_pointers():
    import frappe
    from qorg.qorg.printing.page_break_provisioning import _eligible_child_doctypes

    if frappe.local.site != "qorg-ci.localhost" or not frappe.conf.get("qorg_isolated_runtime_tests"):
        frappe.throw("Diagnostics require the designated isolated QOrg CI site.")
    issues = []
    scanned = 0
    for doctype in _eligible_child_doctypes():
        try:
            meta = frappe.get_meta(doctype, cached=False)
            fields = {f.fieldname: f for f in meta.fields}
            scanned += 1
            for field in fields.values():
                if field.fieldtype != "Dynamic Link":
                    continue
                pointer = fields.get(field.options)
                if not pointer or pointer.fieldtype not in ("Link", "Select") or (
                        pointer.fieldtype == "Link" and pointer.options != "DocType"):
                    issues.append({
                        "doctype": doctype, "dynamic_link": field.fieldname,
                        "pointer": field.options, "pointer_type": pointer.fieldtype if pointer else None,
                        "pointer_options": pointer.options if pointer else None,
                    })
        except Exception as exc:
            issues.append({"doctype":doctype,"metadata_error":type(exc).__name__,"message":str(exc)})
    return {"child_doctypes_scanned":scanned,"invalid_dynamic_links":issues}

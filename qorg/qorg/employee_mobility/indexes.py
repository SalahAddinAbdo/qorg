from __future__ import annotations

import frappe

# Desired performance indexes are retained as an auditable specification. They
# are deliberately not created from the data-provisioning patch because ALTER
# schema DDL statements cause an implicit commit in Frappe v16 after
# the patch has written records. Functional installation must never depend on
# these optional performance indexes.
INDEXES = {
    "Employee Time Permission": {
        "qorg_time_employee_date": ["employee", "permission_date", "workflow_state"],
    },
    "Travel Request": {
        "qorg_travel_employee_state": ["employee", "workflow_state", "qorg_departure"],
    },
    "Travel Report": {
        "qorg_report_state_due": ["workflow_state", "report_due", "company"],
    },
    "Vehicle Request": {
        "qorg_vehicle_window": ["vehicle", "required_from", "required_until", "docstatus"],
        "qorg_driver_window": ["driver", "required_from", "required_until", "docstatus"],
    },
    "Vehicle Trip": {
        "qorg_trip_window": ["vehicle", "planned_departure", "planned_return", "docstatus"],
    },
}


def provision():
    """Return index readiness without issuing DDL in a transactional patch.

    Indexes are optional performance enhancements. Existing indexes are
    preserved and reported. Missing indexes are deferred rather than created
    with raw schema DDL while the migration patch owns an open transaction.
    """
    result = []
    for doctype, definitions in INDEXES.items():
        if not frappe.db.exists("DocType", doctype):
            for name in definitions:
                result.append({"doctype": doctype, "index": name, "status": "skipped-missing-doctype"})
            continue

        columns = _columns(doctype)
        existing = _indexes(doctype)
        for name, fields in definitions.items():
            missing = [field for field in fields if field not in columns]
            if missing:
                result.append({
                    "doctype": doctype,
                    "index": name,
                    "status": "skipped-missing-column",
                    "missing": missing,
                })
            elif name in existing:
                result.append({"doctype": doctype, "index": name, "status": "preserved"})
            else:
                result.append({
                    "doctype": doctype,
                    "index": name,
                    "status": "deferred-no-ddl-in-patch",
                    "fields": list(fields),
                })
    return result


def snapshot():
    rows = []
    for doctype, definitions in INDEXES.items():
        if not frappe.db.exists("DocType", doctype):
            continue
        existing = _indexes(doctype)
        rows.extend(f"{doctype}:{name}" for name in definitions if name in existing)
    return sorted(rows)


def _columns(doctype):
    table_name = f"tab{doctype}"
    if frappe.db.db_type == "postgres":
        rows = frappe.db.sql(
            """select column_name from information_schema.columns
            where table_name=%s""",
            (table_name.lower(),),
            as_dict=True,
        )
        return {row.column_name for row in rows}
    rows = frappe.db.sql(f"show columns from `{table_name}`", as_dict=True)
    return {row.Field for row in rows}


def _indexes(doctype):
    table_name = f"tab{doctype}"
    if frappe.db.db_type == "postgres":
        rows = frappe.db.sql(
            """select indexname from pg_indexes where tablename=%s""",
            (table_name.lower(),),
            as_dict=True,
        )
        return {row.indexname for row in rows}
    rows = frappe.db.sql(f"show index from `{table_name}`", as_dict=True)
    return {row.Key_name for row in rows}

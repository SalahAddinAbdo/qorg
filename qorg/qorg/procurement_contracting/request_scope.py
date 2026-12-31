"""Pure project scope resolution shared by procurement lifecycle controls."""

def material_request_header_project(doc):
    """Return the unambiguous header project; support native and QOrg fields."""
    headers = {doc.get("project"), doc.get("custom_project")} - {None, ""}
    return next(iter(headers)) if len(headers) == 1 else None


def material_request_row_project(doc, row):
    """Resolve a row's project with header fallback, not another row's project."""
    projects = {row.get("project"), row.get("custom_project")} - {None, ""}
    if projects:
        return next(iter(projects)) if len(projects) == 1 else None
    return material_request_header_project(doc)


def resolve_material_request_project(doc):
    """Return a project only when the entire request has an unambiguous scope.

    QOrg uses custom_project on the header and ERPNext project on item rows.
    A mixed or partially assigned request without a header must not inherit
    one item's project-specific policy.
    """
    headers = {doc.get("project"), doc.get("custom_project")} - {None, ""}
    if len(headers) > 1:
        return None
    header = next(iter(headers), None)
    projects = set(headers)
    for row in doc.get("items") or []:
        row_projects = {row.get("project"), row.get("custom_project")} - {None, ""}
        projects.update(row_projects or {header})
    return next(iter(projects)) if len(projects) == 1 else None

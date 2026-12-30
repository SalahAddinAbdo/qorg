"""One deterministic selection policy for printing settings consumers."""


def select_print_rule(settings, doctype=None, print_format=None):
    """Exact enabled format, generic enabled DocType, then global defaults."""
    if not doctype:
        return None
    candidates = [row for row in settings.get("qorg_rules") or []
                  if row.enabled and row.document_type == doctype]
    exact = [row for row in candidates if print_format and row.target_print_format == print_format]
    generic = [row for row in candidates if not row.target_print_format]
    return min(exact or generic, key=lambda row: row.idx or 0, default=None)

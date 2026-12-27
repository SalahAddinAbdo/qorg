"""Travel operational state is independent of an optional approval workflow."""

def is_closed(doc):
    # Legacy workflow-closed requests may lack the timestamp. Preserve the
    # legacy marker unless a controlled reopen has already superseded it.
    return bool(doc.get("qorg_closed_on") or (doc.get("workflow_state") == "Closed" and not doc.get("qorg_reopened_on")))


def is_open_submitted(doc):
    return doc.docstatus == 1 and not is_closed(doc)


def can_depart(doc):
    return is_open_submitted(doc) and not doc.get("qorg_returned")


def can_return(doc):
    return is_open_submitted(doc) and bool(doc.get("qorg_departed"))


def can_claim(doc):
    return is_open_submitted(doc) and bool(doc.get("qorg_returned"))

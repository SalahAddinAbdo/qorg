from __future__ import annotations

import json
from typing import Any

import frappe

# Exact labels created by the retired standard Workspace integration.
# Exact matching avoids deleting user-created cards that merely use a Q Org prefix.
MANAGED_CARD_LABELS = frozenset(
    {
        "Q Org - Planning Forms",
        "Q Org - Control Forms",
        "Q Org - Performance Reports",
        "Q Org - Assurance Reports",
        "Q Org - Finance Forms",
        "Q Org - Finance Reports",
        "Q Org - People & Opportunities",
        "Q Org - Volunteer & Internship",
        "Q Org - Task Forms",
        "Q Org - Task Reports",
        "Q Org - Workflow",
        "Q Org - Documents & Printing",
    }
)
MANAGED_BLOCK_PREFIX = "qorg_standard_card_"
MANAGED_SPACER_ID = "qorg_standard_cards_spacer"


def _row_value(row: Any, key: str) -> Any:
    if hasattr(row, "get"):
        return row.get(key)
    return None


def _is_managed_card(row: Any) -> bool:
    return (
        _row_value(row, "type") == "Card Break"
        and str(_row_value(row, "label") or "") in MANAGED_CARD_LABELS
    )


def _remove_managed_link_groups(rows: list[Any]) -> bool:
    """Remove an exact managed Card Break and the link rows belonging to it."""
    kept: list[Any] = []
    changed = False
    discard_group = False

    for row in rows:
        if _row_value(row, "type") == "Card Break":
            discard_group = _is_managed_card(row)
            if discard_group:
                changed = True
                continue
        if discard_group:
            changed = True
            continue
        kept.append(row)

    if changed:
        rows[:] = kept
    return changed


def _content_card_name(block: Any) -> str:
    if not isinstance(block, dict):
        return ""
    data = block.get("data")
    if not isinstance(data, dict):
        data = {}
    return str(block.get("card_name") or data.get("card_name") or "")


def _is_managed_card_block(block: Any) -> bool:
    if not isinstance(block, dict):
        return False
    block_id = str(block.get("id") or "")
    card_name = _content_card_name(block)
    return (
        card_name in MANAGED_CARD_LABELS
        or (block_id.startswith(MANAGED_BLOCK_PREFIX) and card_name in MANAGED_CARD_LABELS)
    )


def _clean_content(value: Any) -> tuple[Any, bool]:
    if not isinstance(value, list):
        return value, False

    has_managed_card = any(_is_managed_card_block(block) for block in value)
    cleaned = []
    for block in value:
        if _is_managed_card_block(block):
            continue
        if (
            has_managed_card
            and isinstance(block, dict)
            and str(block.get("id") or "") == MANAGED_SPACER_ID
        ):
            continue
        cleaned.append(block)
    return cleaned, len(cleaned) != len(value)


def _remove_managed_content_blocks(doc: Any) -> bool:
    raw = doc.get("content")
    if not raw:
        return False

    was_string = isinstance(raw, str)
    try:
        value = json.loads(raw) if was_string else raw
    except (TypeError, ValueError):
        # Do not rewrite malformed or non-JSON content.
        return False

    cleaned, changed = _clean_content(value)
    if not changed:
        return False

    doc.content = json.dumps(cleaned, separators=(",", ":")) if was_string else cleaned
    return True


def execute():
    """Remove only QOrg-owned cards formerly injected into Workspace records."""
    if not frappe.db.exists("DocType", "Workspace"):
        return

    for name in frappe.get_all("Workspace", pluck="name"):
        doc = frappe.get_doc("Workspace", name)
        links_changed = _remove_managed_link_groups(doc.get("links") or [])
        content_changed = _remove_managed_content_blocks(doc)
        if links_changed or content_changed:
            # A standard Workspace may already contain unrelated stale links.
            # This patch must not validate or repair those external records; it only
            # removes QOrg-owned navigation rows. Keep normal Workspace validation
            # while bypassing unrelated Link existence checks for this cleanup save.
            doc.flags.ignore_links = True
            doc.save(ignore_permissions=True)

    frappe.clear_document_cache("Workspace")
    frappe.clear_cache()

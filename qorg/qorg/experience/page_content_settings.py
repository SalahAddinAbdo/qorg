"""Compatibility adapter for page metric rows, without database writes.

The current page editor auto-fills doctype_name for a linked Widget Definition.
That value is a *derived hint*, not a second independent source. Phase 2
normalizes it before applying the strict phase-1 content contract.
"""
from __future__ import annotations
from typing import Any, Mapping
from qorg.qorg.experience.page_content_contract import ContentContractError, normalize_item


def normalize_page_row(row: Mapping[str, Any], *, page: str,
                       widget_type: str | None = None,
                       widget_doctype: str | None = None):
    data = dict(row)
    if data.get('widget_definition') and data.get('doctype_name'):
        if not widget_doctype or data['doctype_name'] != widget_doctype:
            raise ContentContractError('Widget and direct DocType source conflict')
        data['doctype_name'] = None
    return normalize_item(data, page=page, widget_type=widget_type)

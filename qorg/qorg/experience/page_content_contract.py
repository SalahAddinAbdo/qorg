"""Phase 1: pure, side-effect-free page content contract.

This module does not replace the existing runtime until the migration and
renderer are integrated in later phases. No Frappe imports are intentional.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

PAGES = frozenset({'executive-brief', 'my-work-center', 'experience-preview'})
SOURCE_TYPES = frozenset({'Direct DocType', 'Widget Definition', 'Registered Indicator'})
CONTENT_TYPES = frozenset({'Metric', 'Chart', 'Table'})
CARD_DESIGNS = frozenset({'Standard Card', 'Summary Card'})
PLACEMENTS = frozenset({'Automatic', 'After Metrics', 'Before Main Content', 'After Main Content'})
INTERACTIONS = frozenset({'Open Filtered List', 'Open Report', 'Open Workspace', 'Filter My Work', 'Open Breakdown', 'No Action'})

class ContentContractError(ValueError):
    """An item cannot be represented safely under the page content contract."""

@dataclass(frozen=True)
class ContentItem:
    page: str
    row_id: str
    order: int
    label: str
    source_type: str
    source_reference: str
    content_type: str
    card_design: str | None
    placement: str
    interaction: str
    enabled: bool


def normalize_item(row: Mapping[str, Any], *, page: str, widget_type: str | None = None) -> ContentItem:
    """Validate configuration shape only; permissions and filters are runtime concerns.

    Direct DocType metrics require no Widget Definition. Widget Definition is
    authoritative for the type of a linked item. A registered indicator is a
    legacy/approved provider, not an implicit fallback for empty settings.
    """
    if page not in PAGES:
        raise ContentContractError('Unsupported page')
    sources = [(name, row.get(field)) for name, field in (
        ('Direct DocType', 'doctype_name'),
        ('Widget Definition', 'widget_definition'),
        ('Registered Indicator', 'registered_indicator'),
    ) if row.get(field)]
    if len(sources) != 1:
        raise ContentContractError('Exactly one source must be selected')
    source_type, reference = sources[0]
    if source_type == 'Widget Definition':
        if widget_type not in CONTENT_TYPES:
            raise ContentContractError('Linked widget must resolve to Metric, Chart or Table')
        kind = widget_type
    else:
        kind = 'Metric'
        if widget_type is not None:
            raise ContentContractError('Direct and registered metrics cannot override content type')
    design = row.get('card_design') or ('Summary Card' if source_type == 'Widget Definition' and kind == 'Metric' else 'Standard Card')
    if kind == 'Metric':
        if design not in CARD_DESIGNS:
            raise ContentContractError('Invalid card design')
    elif row.get('card_design'):
        raise ContentContractError('Charts and tables cannot use a metric card design')
    else:
        design = None
    placement = row.get('display_placement') or 'Automatic'
    if placement not in PLACEMENTS:
        raise ContentContractError('Invalid placement')
    if kind == 'Metric' and placement != 'Automatic':
        raise ContentContractError('Metric card placement is controlled by its design row')
    interaction = row.get('click_action') or 'No Action'
    if interaction not in INTERACTIONS:
        raise ContentContractError('Unsupported interaction')
    if interaction == 'Open Filtered List' and kind == 'Metric' and source_type == 'Widget Definition' and widget_type != 'Metric':
        raise ContentContractError('List action requires a navigable metric source')
    label = str(row.get('label') or '').strip()
    if not label:
        raise ContentContractError('Label is required')
    try:
        order = int(row.get('idx') or 0)
    except (ValueError, TypeError):
        raise ContentContractError('Invalid row order') from None
    if order < 0:
        raise ContentContractError('Negative row order')
    return ContentItem(page, str(row.get('name') or ''), order, label, source_type,
                       str(reference), kind, design, placement, interaction,
                       bool(row.get('enabled', 1)))


def arrange_items(items: list[ContentItem]) -> dict[str, list[ContentItem]]:
    """Keep source-table order within each visual group; never add defaults."""
    groups: dict[str, list[ContentItem]] = {'standard': [], 'summary': [], 'visualizations': []}
    for item in sorted((x for x in items if x.enabled), key=lambda x: x.order):
        if item.content_type != 'Metric':
            groups['visualizations'].append(item)
        elif item.card_design == 'Standard Card':
            groups['standard'].append(item)
        else:
            groups['summary'].append(item)
    return groups


def navigation_contract(item: ContentItem, *, resolved_target: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Fail closed: never manufacture a route from a multi-source aggregate.

    A future authorized resolver must provide the actual route and effective
    filters. This function intentionally does not accept arbitrary client URLs.
    """
    if item.interaction == 'No Action':
        return {'action': 'No Action', 'available': False}
    target = dict(resolved_target or {})
    allowed = {
        'Open Filtered List': 'doctype',
        'Open Report': 'report',
        'Open Workspace': 'workspace',
        'Filter My Work': 'work_filter',
        'Open Breakdown': 'breakdown',
    }
    key = allowed.get(item.interaction)
    if not key or not target.get(key):
        return {'action': 'No Action', 'available': False, 'reason': 'Unresolved authorized destination'}
    return {'action': item.interaction, 'available': True, 'target': target}

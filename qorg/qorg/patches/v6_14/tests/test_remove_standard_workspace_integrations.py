from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "remove_standard_workspace_integrations.py"
frappe_stub = types.ModuleType("frappe")
sys.modules.setdefault("frappe", frappe_stub)
spec = importlib.util.spec_from_file_location("workspace_cleanup_patch", MODULE_PATH)
patch = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(patch)


def test_removes_only_exact_managed_link_group():
    rows = [
        {"type": "Card Break", "label": "ERPNext"},
        {"type": "Link", "label": "Project"},
        {"type": "Card Break", "label": "Q Org - Planning Forms"},
        {"type": "Link", "label": "Project Result"},
        {"type": "Card Break", "label": "Q Org - User Custom Card"},
        {"type": "Link", "label": "Keep Me"},
        {"type": "Card Break", "label": "Accounting"},
        {"type": "Link", "label": "Journal Entry"},
    ]
    assert patch._remove_managed_link_groups(rows) is True
    assert [row["label"] for row in rows] == [
        "ERPNext", "Project", "Q Org - User Custom Card", "Keep Me",
        "Accounting", "Journal Entry",
    ]


def test_removes_managed_content_and_its_spacer_only():
    content = [
        {"id": "erpnext", "type": "card", "data": {"card_name": "Projects"}},
        {"id": "qorg_standard_cards_spacer", "type": "spacer"},
        {
            "id": "qorg_standard_card_0",
            "type": "card",
            "data": {"card_name": "Q Org - Planning Forms"},
        },
        {
            "id": "qorg_standard_card_custom",
            "type": "card",
            "data": {"card_name": "Q Org - User Custom Card"},
        },
    ]
    cleaned, changed = patch._clean_content(content)
    assert changed is True
    assert [block["id"] for block in cleaned] == ["erpnext", "qorg_standard_card_custom"]


def test_does_not_remove_standalone_spacer_or_custom_prefixed_card():
    content = [
        {"id": "qorg_standard_cards_spacer", "type": "spacer"},
        {
            "id": "custom",
            "type": "card",
            "data": {"card_name": "Q Org - User Custom Card"},
        },
    ]
    cleaned, changed = patch._clean_content(content)
    assert changed is False
    assert cleaned == content


def test_malformed_content_is_not_rewritten():
    class Doc(dict):
        content = None

    doc = Doc(content="not-json")
    assert patch._remove_managed_content_blocks(doc) is False
    assert doc["content"] == "not-json"


def test_string_content_preserves_unmanaged_blocks():
    class Doc(dict):
        content = None

    original = [
        {"id": "standard", "type": "card", "data": {"card_name": "Projects"}},
        {
            "id": "qorg_standard_card_2",
            "type": "card",
            "data": {"card_name": "Q Org - Task Reports"},
        },
    ]
    doc = Doc(content=json.dumps(original))
    assert patch._remove_managed_content_blocks(doc) is True
    assert json.loads(doc.content) == [original[0]]


def test_execute_ignores_unrelated_stale_workspace_links(monkeypatch):
    class Flags:
        ignore_links = False

    class Doc(dict):
        def __init__(self):
            super().__init__(
                links=[
                    {"type": "Card Break", "label": "Q Org - Planning Forms"},
                    {"type": "Link", "label": "Project Result"},
                    {"type": "Card Break", "label": "Existing"},
                    {"type": "Link", "label": "Daily Work Summary Group"},
                ],
                content="[]",
            )
            self.flags = Flags()
            self.saved = False

        def save(self, ignore_permissions=False):
            assert ignore_permissions is True
            assert self.flags.ignore_links is True
            self.saved = True

    doc = Doc()
    patch.frappe.db = types.SimpleNamespace(exists=lambda *args: True)
    patch.frappe.get_all = lambda *args, **kwargs: ["Projects"]
    patch.frappe.get_doc = lambda *args: doc
    patch.frappe.clear_document_cache = lambda *args: None
    patch.frappe.clear_cache = lambda: None

    patch.execute()

    assert doc.saved is True
    assert [row["label"] for row in doc["links"]] == [
        "Existing", "Daily Work Summary Group"
    ]

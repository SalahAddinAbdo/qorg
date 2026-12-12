"""Source contract checks for the page configuration extension."""
import json
from pathlib import Path


def test_page_settings_fields():
    root = Path(__file__).resolve().parents[1]
    data = json.loads((root / "qorg/doctype/experience_settings/experience_settings.json").read_text())
    names = {item["fieldname"] for item in data["fields"]}
    assert {"enable_executive_brief", "enable_my_work", "enable_experience_preview", "page_use_theme"} <= names
    assert len(names) == len(data["fields"])
    assert set(data["field_order"]) == names


def test_widget_placements():
    root = Path(__file__).resolve().parents[1]
    for name in ("widget_definition", "widget_profile_row"):
        data = json.loads((root / f"qorg/doctype/{name}/{name}.json").read_text())
        placement = next(item for item in data["fields"] if item["fieldname"] == "placement")
        assert "My Work Center" in placement["options"].split("\n")

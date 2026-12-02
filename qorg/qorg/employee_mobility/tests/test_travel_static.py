import ast, json
from pathlib import Path
ROOT=Path(__file__).parents[3]

def test_short_travel_names_and_standard_children():
    for folder,name in (("travel_task","Travel Task"),("travel_companion","Travel Companion"),("travel_fund","Travel Fund"),("travel_settings","Travel Settings")):
        data=json.loads((ROOT/"qorg/doctype"/folder/f"{folder}.json").read_text())
        assert data["name"]==name and len(name.split())<=2 and data["custom"]==0

def test_standard_travel_request_is_extended_not_replaced():
    assert not (ROOT/"qorg/doctype/travel_request").exists()
    hooks=(ROOT/"hooks.py").read_text()
    assert "TravelRequestMixin" in hooks and "public/js/travel_request.js" in hooks

def test_clean_install_field_ownership_and_conflicts():
    setup=(ROOT/"qorg/employee_mobility/travel_setup.py").read_text()
    assert 'module="QOrg"' in setup and "is_system_generated=1" in setup
    assert "Conflicting interface field" in setup

def test_travel_python_parses():
    for name in ("travel.py","travel_api.py","travel_setup.py","travel_fields.py"):
        ast.parse((ROOT/"qorg/employee_mobility"/name).read_text())

from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]

def test_desk_runtime_does_not_depend_on_frappe_ready():
    for name in ("qorg_smart_desktop_v223.js", "qorg_surface_runtime.js", "experience_component_runtime.js", "mobile_experience.js"):
        text=(ROOT/"public/js"/name).read_text()
        assert "frappe.ready(" not in text
        assert "DOMContentLoaded" in text

def test_journey_mount_validates_direct_anchor_parent():
    text=(ROOT/"public/js/journey_experience.js").read_text()
    assert "anchor.parentNode === point" in text
    assert "point.prepend(host)" in text

def test_optional_shared_cost_cycle_does_not_break_import():
    text=(ROOT/"qorg/experience/journeys.py").read_text()
    assert 'if "Shared Cost Allocation" in CYCLE_REGISTRY:' in text
    assert 'CYCLE_REGISTRY["Shared Cost Allocation"]' not in text.split('if "Shared Cost Allocation" in CYCLE_REGISTRY:')[0]

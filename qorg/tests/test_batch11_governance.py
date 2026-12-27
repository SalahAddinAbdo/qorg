from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_profile_link_resolves_document_name_to_key():
    text=(ROOT/'qorg/experience/widget_registry.py').read_text()
    assert 'fields=["name", "widget_key"]' in text
    assert 'overrides[record.widget_key] = overrides[record.name]' in text

def test_executive_respects_hidden_widget():
    text=(ROOT/'qorg/page/executive_brief/executive_brief.js').read_text()
    assert 'allowed_widget_keys' in text
    assert 'allowed.includes("executive_metrics")' not in text
    assert 'experiencePageComponents?.mount' in text
    assert 'allowed.includes("attention_center")' in text

def test_my_work_avoids_repeated_document_cards():
    text=(ROOT/'qorg/page/my_work_center/my_work_center.js').read_text()
    assert 'const displayed = new Set()' in text
    assert 'if (displayed.has(identity)) return;' in text
    assert 'boundWidgets.length ? ""' in text

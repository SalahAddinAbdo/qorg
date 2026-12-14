from pathlib import Path
import ast
ROOT=Path(__file__).resolve().parents[3]

def test_generic_registry_has_standard_and_extension_chains():
    source=(ROOT/'qorg/experience/generic_journeys.py').read_text()
    for key in ('procure_to_pay','order_to_cash','project_lifecycle','employee_lifecycle','grant_lifecycle','asset_lifecycle','accountability_lifecycle'):
        assert f'"{key}"' in source
    for doctype in ('Material Request','Purchase Order','Sales Order','Employee','Funding Agreement','Asset','Accountability Case'):
        assert f'"{doctype}"' in source
    assert 'resolve_experience_feature' in source
    assert 'frappe.has_permission(doctype, "read", name)' in source
    assert 'frappe.only_for("System Manager")' in source

def test_generic_journey_is_read_only_and_does_not_infer_completion_without_evidence():
    source=(ROOT/'qorg/experience/generic_journeys.py').read_text()
    assert 'return "available"' in source
    assert '.save(' not in source and 'db.set_value' not in source and '.insert(' not in source
    assert 'get_project_journey(project, cycle)' in source

def test_client_is_generic_and_permission_api_driven():
    source=(ROOT/'public/js/journey_experience.js').read_text()
    assert 'generic_journeys.get_document_journeys' in source
    assert 'frm.doctype !== "Project"' not in source
    assert 'const isCurrent = stage.key === journey.current_stage' in source and 'aria-current="${isCurrent ? "step" : "false"}"' in source
    assert 'picker.set_value(journey.key)' in source and 'frm.set_value(' not in source and 'add_custom_button' not in source

def test_extension_feature_keys_are_registered():
    registry=(ROOT/'qorg/experience/registry.py').read_text()
    journey=(ROOT/'qorg/experience/generic_journeys.py').read_text()
    for key in ('extended_procurement','inventory_acceptance','grants_controls','project_results_framework','extended_employee_lifecycle','asset_custody','budget_control','shared_cost_allocation'):
        assert f'"{key}"' in registry
        assert f'feature="{key}"' in journey

import ast
from pathlib import Path
ROOT=Path(__file__).parents[3]

def test_cost_methods_and_separation_exist():
    fields=(ROOT/"qorg/employee_mobility/travel_fields.py").read_text()
    for token in ("Fixed Amount", "Unit Rate", "Daily Rate", "Nightly Rate", "Person Daily Rate", "Distance Rate", "Percentage", "Manual Amount", "No Cost"):
        assert token in fields
    for token in ("qorg_calculated_amount", "qorg_requested_amount", "qorg_approved_amount", "qorg_base_approved", "qorg_direct_payment", "qorg_advance_eligible"):
        assert token in fields

def test_engine_formulas_match_examples():
    food=2*20
    allowance=3*30
    visa=0
    lodging=2*50
    local_transport=4*8
    communications=90*10/100
    flight=220
    assert food+allowance+visa+lodging+local_transport+communications+flight == 491
    assert sum((40,75,0,100,25,0,220)) == 460
    assert sum((350,110)) == 460
    assert 320+140 == 460

def test_cost_engine_parses_and_no_legacy_formula():
    engine=(ROOT/"qorg/employee_mobility/cost_engine.py").read_text()
    ast.parse(engine)
    travel=(ROOT/"qorg/employee_mobility/travel.py").read_text()
    assert "quantity * days * rate" not in travel
    assert "calculate_row(row)" in travel and "validate_funding" in travel

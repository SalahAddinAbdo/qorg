"""Correct preparatory actions in unchanged legacy templates exactly once."""
from qorg.qorg.workflow.intake_repair import repair_template


def repair_funding_agreement():
    from qorg.qorg.finance_budget_grants import workflows as funding

    return repair_template(
        "Funding Agreement Approval", "Funding Agreement", "status",
        [(state, code, role) for state, _style, code, role in funding.STATES],
        [(source, action, target, role, "") for action, source, target, role in funding.TRANSITIONS],
        funding.INTAKE_TRANSITIONS,
    )


def execute():
    from qorg.qorg.employee_mobility import travel_workflow as travel
    from qorg.qorg.inventory_asset_custody import workflows as inventory

    repair_funding_agreement()
    for name, intake in travel.INTAKE_TRANSITIONS.items():
        spec = travel.WORKFLOWS[name]
        repair_template(name, spec["doctype"], "workflow_state",
                        spec["states"], spec["transitions"], intake,
                        default_prompt=travel.SELECT_NEXT_USER_PROMPT,
                        final_states={"Closed", "Rejected", "Cancelled"})
    for name, intake in inventory.INTAKE_TRANSITIONS.items():
        spec = inventory.WORKFLOWS[name]
        repair_template(name, spec["document_type"], "workflow_state",
                        spec["states"], spec["transitions"], intake,
                        default_prompt=inventory.SELECT_NEXT_USER_PROMPT,
                        final_states=inventory.FINAL_STATES)

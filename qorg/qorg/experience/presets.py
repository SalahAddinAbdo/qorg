"""Built-in QOrg experience presets.

Presets are templates only. Runtime selection uses persisted Experience Profiles,
so customers may change ordering without forking application code.
"""
from copy import deepcopy

WORKSPACES = {
    "management": "Management Overview",
    "finance": "Finance and Funding",
    "people": "People and Workforce",
    "projects": "Projects and Results",
    "procurement": "Procurement and Contracts",
    "inventory": "Inventory and Assets",
    "governance": "Documents and Governance",
    "travel": "Travel and Fleet Operations",
    "administration": "Administration and Setup",
}

PRESETS = {
    "Sales and Procurement": ("procurement", "finance", "inventory", "projects", "management"),
    "Finance and Inventory": ("finance", "inventory", "procurement", "management", "administration"),
    "Projects and Tasks": ("projects", "people", "finance", "management", "governance"),
    "Nonprofit and Grants": ("projects", "finance", "management", "people", "governance"),
    "Governance and Compliance": ("governance", "management", "projects", "people", "administration"),
    "HR and Workforce": ("people", "projects", "management", "finance", "administration"),
}

FEATURES_BY_MODULE = {
    "procurement": "extended_procurement",
    "travel": "fleet_management",
}


def get_preset_modules(preset: str) -> list[dict]:
    keys = PRESETS.get(preset) or ()
    return [
        {
            "module_key": key,
            "label": WORKSPACES[key],
            "workspace": WORKSPACES[key],
            "feature_key": FEATURES_BY_MODULE.get(key),
            "sequence": (index + 1) * 10,
            "show_on_mobile": index < 4,
            "enabled": True,
        }
        for index, key in enumerate(keys)
    ]


def get_presets() -> dict:
    return {name: get_preset_modules(name) for name in PRESETS}

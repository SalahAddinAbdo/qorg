"""Built-in organization experience presets.

Presets are presentation templates only. They order existing Workspaces and never
change roles, permissions, workflows or company features.
"""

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
    "Standard Organization": ("management", "projects", "finance", "people", "procurement", "inventory", "governance", "travel", "administration"),
    "Projects and Grants": ("projects", "finance", "management", "procurement", "governance", "people", "inventory", "travel", "administration"),
    "Operations and Assets": ("inventory", "travel", "procurement", "projects", "finance", "management", "people", "governance", "administration"),
    "People and Workforce": ("people", "projects", "management", "finance", "travel", "governance", "procurement", "inventory", "administration"),
    "Governance and Assurance": ("governance", "management", "projects", "finance", "people", "procurement", "inventory", "travel", "administration"),
    "Commercial and Supply": ("procurement", "inventory", "finance", "projects", "management", "people", "governance", "travel", "administration"),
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

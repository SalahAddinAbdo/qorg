"""Compatibility entrypoints for Project and Employee Frappe UI islands."""

def provision_project_insights():
    from qorg.qorg.project_management.island_provisioning import provision_island_views
    provision_island_views()


def provision_employee_insights():
    from qorg.qorg.project_management.island_provisioning import provision_island_views
    provision_island_views()

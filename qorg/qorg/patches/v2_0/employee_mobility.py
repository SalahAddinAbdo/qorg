from qorg.qorg.employee_mobility.migration import reconcile
from qorg.qorg.employee_mobility.provisioning import provision

def execute():
    reconcile(dry_run_only=False)
    provision()

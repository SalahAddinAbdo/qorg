from qorg.qorg.service_allowance.register_report import execute_register

def execute(filters=None):
    return execute_register(filters, fixed_type='Volunteer Allowance')

from qorg.qorg.employee_mobility.settings import require_fleet_enabled

def validate_fleet_company(doc, method=None):
    company = doc.get("company")
    if company:
        require_fleet_enabled(company)

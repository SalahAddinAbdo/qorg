def get_data():
    return {
        "fieldname": "source_name",
        "transactions": [
            {"label": "Processing", "items": ["Leave Application", "Additional Salary"]},
            {"label": "Ledger", "items": ["Time Permission Ledger"]},
        ],
        "non_standard_fieldnames": {
            "Leave Application": "name",
            "Additional Salary": "ref_docname",
            "Time Permission Ledger": "source_name",
        },
    }

from frappe import _


def get_data(data=None):
    return {
        "fieldname": "procurement_process",
        "non_standard_fieldnames": {
            "Contract": "qorg_procurement_process",
            "Accountability Case": "procurement_process",
        },
        "transactions": [
            {"label": _("Publication and Bids"), "items": [
                "Procurement Notice", "Procurement Submission", "Procurement Bid Opening", "Bid Precheck",
            ]},
            {"label": _("Evaluation and Award"), "items": [
                "Technical Evaluation", "Financial Evaluation", "Evaluation Summary",
                "Award Recommendation", "Award Decision",
            ]},
            {"label": _("Contracting and Accountability"), "items": [
                "Contract", "Commitment Ledger", "Procurement Amendment",
                "Procurement Clarification", "Accountability Case",
            ]},
        ],
    }

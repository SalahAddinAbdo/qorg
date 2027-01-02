"""Shared effective-date and closeout eligibility rules."""
from frappe.utils import getdate


def target_applies(row, posting_date):
    date=getdate(posting_date)
    return (not row.target_effective_from or getdate(row.target_effective_from)<=date) and (not row.target_effective_to or getdate(row.target_effective_to)>=date)


def permits_post_closeout_adjustment(run, company):
    if not run or run.run_type!="Adjustment" or not (run.donor_approval_reference or "").strip():
        return False
    from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting
    from frappe.utils import cint
    return bool(cint(get_company_effective_setting("allow_post_closeout_adjustment", company, default=0)))


def eligibility_window(*records):
    """The intersection of the approved funding and budget-line dates."""
    starts=[getdate(r.get("eligibility_start_date")) for r in records if r and r.get("eligibility_start_date")]
    ends=[getdate(r.get("eligibility_end_date")) for r in records if r and r.get("eligibility_end_date")]
    return max(starts) if starts else None, min(ends) if ends else None

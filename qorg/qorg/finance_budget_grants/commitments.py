from __future__ import annotations
from collections import defaultdict
import frappe
from frappe.utils import flt

UPSTREAM_STAGES = ("Requested", "Reserved", "Ordered", "Contracted", "Received", "Accepted")
ALL_STAGES = UPSTREAM_STAGES + ("Invoiced", "Paid", "Released", "Cancelled")

def _signed(row):
    return flt(row.amount) * (-1 if row.direction == "Decrease" else 1)

def commitment_snapshot(project=None, budget_line=None, company=None, currency=None):
    filters = {"docstatus": ["<", 2]}
    for key, value in (("project", project), ("budget_line", budget_line), ("company", company)):
        if value:
            filters[key] = value
    totals = defaultdict(float)
    chains = []
    from qorg.qorg.finance_period_control.source_reconciliation import event_amount, COMMITMENT_STAGES
    from qorg.qorg.finance_period_control.currency_basis import line_rate
    ledgers = [frappe.get_doc("Commitment Ledger", name)
               for name in frappe.get_all("Commitment Ledger", filters=filters, pluck="name")]
    from qorg.qorg.finance_period_control.receipt_coverage import receipt_coverage
    coverage = receipt_coverage(ledgers)
    by_ledger = defaultdict(float)
    for (ledger_name, _period), amount in coverage.items():
        by_ledger[ledger_name] += amount
    for ledger in ledgers:
        stages = defaultdict(float)
        references = []
        entries=ledger.get("entries") or []
        modern=any(row.get("commitment_effect") in ("Increase Open Commitment","Decrease Open Commitment","Information Only") for row in entries)
        company_currency=frappe.get_cached_value("Company",ledger.company,"default_currency")
        line=frappe.get_doc("Budget Line",ledger.budget_line) if ledger.budget_line else None
        output_currency=currency or (line.get("currency") if line and budget_line else company_currency) or company_currency
        if modern:
            if output_currency==company_currency:rate=1
            elif line and output_currency==line.get("currency"):rate=line_rate(line,company_currency)
            else:
                # Reject mismatched currency for a specific line; portfolio filtering remains explicit.
                if budget_line:frappe.throw("Requested commitment currency does not match the Budget Line.")
                continue
        else:
            if output_currency==ledger.currency:rate=1
            elif ledger.currency==company_currency and line and output_currency==line.get("currency"):rate=line_rate(line,company_currency)
            elif line and ledger.currency==line.get("currency") and output_currency==company_currency:rate=1/line_rate(line,company_currency)
            else:
                if budget_line:frappe.throw("Legacy commitment currency does not match the Budget Line.")
                continue
        balances=defaultdict(float)
        for row in entries:
            amount=event_amount(row) if modern else flt(row.amount)
            signed=amount/rate * (-1 if row.direction=="Decrease" else 1)
            stages[row.stage] += signed
            if row.get("commitment_effect")!="Information Only":balances[row.stage]+=signed
            references.append((row.reference_doctype, row.reference_name, row.stage))
        upstream = max([max(stages.get(stage, 0), 0) for stage in UPSTREAM_STAGES] or [0])
        invoiced = max(stages.get("Invoiced", 0), 0)
        released = max(-(stages.get("Released", 0) + stages.get("Cancelled", 0)), 0)
        if modern:
            # Conversion and GL matching already create signed decreases.
            # Do not subtract invoice totals a second time or treat receipt/payment as open.
            open_amount=max(sum(max(balances.get(stage,0),0) for stage in COMMITMENT_STAGES)
                            -max(balances.get("Released",0),0),0)
        else:
            open_amount = max(upstream - invoiced - released, 0)
        raw_open = open_amount
        recognized = min(open_amount, by_ledger[ledger.name] / rate) if modern else 0
        open_amount = max(open_amount - recognized, 0)
        totals["receipt_gl_coverage"] += recognized
        totals["raw_open_commitment"] += raw_open
        for stage in ALL_STAGES:
            totals[stage.lower()] += stages.get(stage, 0)
        totals["open_commitment"] += open_amount
        chains.append({
            "ledger": ledger.name,
            "company": ledger.company,
            "project": ledger.project,
            "budget_line": ledger.budget_line,
            "currency": output_currency,
            "open_commitment": flt(open_amount),
            "raw_open_commitment":flt(raw_open),
            "receipt_gl_coverage":flt(recognized),
            "stages": dict(stages),
            "references": references,
        })
    result = {key: flt(value) for key, value in totals.items()}
    result["chains"] = chains
    return result

def get_open_commitments(project=None, budget_line=None, company=None, currency=None):
    snapshot = commitment_snapshot(project, budget_line, company, currency)
    snapshot["initial_commitment"] = flt(snapshot.get("requested")) + flt(snapshot.get("reserved"))
    snapshot["contract_commitment"] = flt(snapshot.get("contracted"))
    return snapshot

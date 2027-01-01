from decimal import Decimal

import frappe
from frappe import _
from .decimal_utils import decimal, require_exact_hundred, score
from .evaluation_engine import individual_average, weighted_member_average, consensus_score, financial_score, weighted_result
from .bid_versions import load_effective
from .exceptions import EvaluationError


def _number(value):
    return decimal(value if value not in (None, "") else 0)


def technical_result(criteria, entries, threshold, *, final, members=None):
    """Calculate a repeatable result. Missing assessments are pending, never a pass."""
    by_criterion = {}
    criterion_names = {row["criterion"] for row in criteria}
    if len(criterion_names) != len(criteria) or not criteria:
        raise EvaluationError("Configure unique technical criteria before evaluation.")
    threshold = _number(threshold)
    if not 0 <= threshold <= 100:
        raise EvaluationError("Technical threshold must be between 0 and 100.")
    for row in entries:
        if row.get("criterion") not in criterion_names:
            raise EvaluationError("Assessment references an unknown technical criterion.")
        if row.get("submitted") and not row.get("excluded"):
            by_criterion.setdefault(row["criterion"], []).append(dict(row))

    weights = [_number(row.get("weight")) for row in criteria]
    require_exact_hundred(weights, "technical criterion weights")
    total = Decimal("0")
    failed = False
    pending = False
    for criterion, weight in zip(criteria, weights):
        rows = by_criterion.get(criterion["criterion"], [])
        maximum = _number(criterion.get("maximum_score"))
        if maximum <= 0:
            raise EvaluationError("Technical criterion maximum score must be positive.")
        minimum = _number(criterion.get("minimum_passing_score"))
        if not 0 <= minimum <= maximum:
            raise EvaluationError("Criterion minimum passing score must be within its maximum.")
        if not rows:
            pending = True
            continue
        seen = set()
        for row in rows:
            evaluator = row.get("evaluator")
            identity = (evaluator, bool(row.get("is_consensus")) and criterion.get("scoring_method") == "Individual then Consensus")
            if not evaluator or identity in seen:
                raise EvaluationError("Each submitted assessment needs a distinct evaluator per criterion and assessment type.")
            seen.add(identity)
            if members is not None:
                if evaluator not in members:
                    raise EvaluationError("Evaluator is not an eligible assigned committee member.")
                # Do not trust weights supplied through a score sheet.
                row["member_weight"] = members[evaluator]
        method = criterion.get("scoring_method")
        if method in ("Individual Pass Fail", "Consensus Pass Fail"):
            if any(row.get("decision") == "Fail" for row in rows):
                raw = Decimal("0")
                if criterion.get("mandatory") or minimum > 0:
                    failed = True
            elif all(row.get("decision") == "Pass" for row in rows):
                raw = maximum
            else:
                pending = True
                continue
            if method == "Consensus Pass Fail" and len(rows) != 1:
                raise EvaluationError("Consensus pass/fail requires one recorded decision.")
        else:
            for row in rows:
                raw_value = decimal(row.get("score"), "assessment score")
                if not 0 <= raw_value <= maximum:
                    raise EvaluationError("Assessment score is outside the criterion maximum.")
            if method == "Individual Average":
                raw = individual_average(rows)
            elif method == "Weighted Member Average":
                raw = weighted_member_average(rows)
            elif method == "Consensus Score":
                if len(rows) != 1 or not str(rows[0].get("remarks") or "").strip():
                    raise EvaluationError("Record one consensus score with supporting rationale.")
                raw = decimal(rows[0]["score"])
            elif method == "Individual then Consensus":
                consensus = [row for row in rows if row.get("is_consensus")]
                individual = [row for row in rows if not row.get("is_consensus")]
                if len(consensus) != 1 or not individual or not str(consensus[0].get("remarks") or "").strip():
                    if final:
                        raise EvaluationError("Record individual scores and one marked consensus score with rationale.")
                    pending = True
                    continue
                raw = decimal(consensus[0]["score"])
            elif method == "Single Authorized Assessor":
                if len(rows) != 1:
                    raise EvaluationError("A single-assessor criterion requires one submitted score.")
                raw = decimal(rows[0]["score"])
            else:
                # The current schema has no calculation expression or measured-value bands.
                raise EvaluationError("This scoring method has no configured calculation in the current form.")
        if raw < minimum or (criterion.get("mandatory") and raw == 0):
            failed = True
        total += raw / maximum * weight
    if pending and final:
        raise EvaluationError("Complete every configured technical criterion before submission.")
    return score(total), "Pending" if pending else ("Failed" if failed or total < threshold else "Passed")


def _assigned_committee(doc, process, fieldname, *, final):
    expected = process.get(fieldname)
    if not expected or doc.get("committee") != expected:
        frappe.throw(_("Use the committee assigned to this procurement process."))
    committee = frappe.get_doc("Procure Committee", expected)
    if committee.company != process.company or committee.docstatus != 1 or committee.disabled:
        frappe.throw(_("The assigned committee is not an active submitted committee of this company."))
    members = {r.user: r.member_weight for r in committee.members if r.active and r.voting_member and not r.recused and not r.alternate_for}
    if final and not members:
        frappe.throw(_("No eligible voting committee members are configured."))
    return members


def calculate_technical(doc):
    from .doctype_validators import validate_evaluation_source
    validate_evaluation_source(doc)
    process = frappe.get_doc("Procurement Process", doc.procurement_process)
    doc.technical_threshold = process.technical_threshold or 0
    final = doc.docstatus == 1
    members = _assigned_committee(doc, process, "technical_committee", final=final)
    criteria = [r.as_dict() for r in process.criteria if r.component == "Technical"]
    try:
        doc.raw_technical_score, doc.result = technical_result(criteria, [r.as_dict() for r in doc.scores or []],
                                                                doc.technical_threshold, final=final, members=members)
    except (ValueError, EvaluationError) as exc:
        frappe.throw(_(str(exc)))


def evaluated_price(row):
    price = _number(row.get("original_price"))
    taxes, extras, discounts = (_number(row.get(key)) for key in ("taxes", "other_evaluated_costs", "discounts"))
    if price <= 0 or min(taxes, extras, discounts) < 0:
        raise EvaluationError("Price must be positive and taxes, extras and discounts cannot be negative.")
    total = price + _number(row.get("arithmetic_corrections")) + taxes + extras - discounts
    if total <= 0:
        raise EvaluationError("Evaluated price must be positive.")
    return total


def calculate_financial(doc):
    from .doctype_validators import validate_evaluation_source
    validate_evaluation_source(doc)
    process = frappe.get_doc("Procurement Process", doc.procurement_process)
    _assigned_committee(doc, process, "financial_committee", final=doc.docstatus == 1)
    if doc.currency != process.currency:
        frappe.throw(_("Financial evaluation currency must match the process currency."))
    try:
        doc.evaluated_price = evaluated_price(doc)
    except (ValueError, EvaluationError) as exc:
        frappe.throw(_(str(exc)))
    # Scoring needs all eligible evaluated prices, so it belongs to the summary.
    doc.lowest_evaluated_price = None
    doc.financial_score = 0


def rank_bids(bids, preliminaries, technical, financial, *, technical_required, financial_required,
              technical_weight, financial_weight, currency):
    """Only terminal decisions enter ranking. Never treat absent data as zero."""
    tw, fw = _number(technical_weight), _number(financial_weight)
    if (not technical_required and tw) or (not financial_required and fw):
        raise EvaluationError("Weights must match the required evaluation components.")
    # A managed method may rely on preliminary qualification only, for example
    # a justified single-source route. It has no scored components. Do not
    # invent weights or rank tied responsive suppliers by document name.
    if technical_required or financial_required:
        require_exact_hundred([tw, fw], "evaluation component weights")
    eligible = []
    excluded = []
    for bid in bids:
        name = bid["name"]
        row = {"supplier": bid["supplier"], "submission": name, "rank": 0, "recommendation": "Disqualified"}
        preliminary = preliminaries.get(name)
        if preliminary not in ("Responsive", "Non-Responsive", "Disqualified"):
            raise EvaluationError(f"Complete the preliminary decision for bid {name}.")
        row["preliminary_result"] = preliminary
        if preliminary != "Responsive":
            excluded.append(row)
            continue
        if technical_required:
            result = technical.get(name)
            if not result or result.get("result") not in ("Passed", "Failed"):
                raise EvaluationError(f"Complete the technical evaluation for bid {name}.")
            row["technical_score"] = decimal(result.get("raw_technical_score"))
            if not 0 <= row["technical_score"] <= 100:
                raise EvaluationError("Technical score must be between 0 and 100.")
            if result["result"] != "Passed":
                row["preliminary_result"] = "Responsive"
                row["rationale"] = "Technical evaluation failed"
                excluded.append(row)
                continue
        else:
            row["technical_score"] = Decimal("0")
        if financial_required:
            fin = financial.get(name)
            if not fin or fin.get("currency") != currency:
                raise EvaluationError(f"Complete the financial evaluation in process currency for bid {name}.")
            row["evaluated_price"] = evaluated_price(fin)
        eligible.append(row)
    lowest = min((row["evaluated_price"] for row in eligible), default=None) if financial_required else None
    for row in eligible:
        row["financial_score"] = financial_score(lowest, row["evaluated_price"]) if financial_required else Decimal("0")
        row["technical_weighted"] = weighted_result(row["technical_score"], tw)
        row["financial_weighted"] = weighted_result(row["financial_score"], fw)
        row["total_score"] = row["technical_weighted"] + row["financial_weighted"]
    eligible.sort(key=lambda row: (-row["total_score"], row.get("evaluated_price") or 0, row["submission"]))
    tie = len(eligible) > 1 and eligible[0]["total_score"] == eligible[1]["total_score"] and eligible[0].get("evaluated_price") == eligible[1].get("evaluated_price")
    last_key = None
    rank = 0
    for index, row in enumerate(eligible, 1):
        key = (row["total_score"], row.get("evaluated_price"))
        if key != last_key:
            rank = index
        last_key = key
        row["rank"] = rank
        row["recommendation"] = "Pending" if tie else ("Recommended" if index == 1 else "Reserve")
    return eligible + excluded, eligible[0]["supplier"] if eligible and not tie else None


def _submitted_map(doctype, process_name, fields):
    records = frappe.get_all(doctype, filters={"procurement_process": process_name, "docstatus": 1},
                             fields=["submission", *fields])
    result = {}
    for row in records:
        if row.submission in result:
            frappe.throw(_("More than one submitted {0} exists for a bid.").format(doctype))
        result[row.submission] = row
    return result


def populate_summary(summary):
    process = frappe.get_doc("Procurement Process", summary.procurement_process)
    process.check_permission("read")
    if process.status not in ("Financial Evaluation Approved", "Combined Evaluation Completed"):
        frappe.throw(_("Financial evaluation must be completed before building the summary."))
    frappe.db.get_value("Procurement Process",process.name,"name",for_update=True)
    duplicate=frappe.db.get_value("Evaluation Summary",{"procurement_process":process.name,"docstatus":["<",2],"name":["!=",summary.name or ""]},"name",for_update=True)
    if duplicate:frappe.throw(_("An active Evaluation Summary already exists for this process."))
    method = frappe.get_doc("Procurement Method", process.procurement_method)
    bids = load_effective(process.name)
    if len(bids) < int(method.default_minimum_quotations or 0):
        frappe.throw(_("The configured minimum number of valid quotations has not been met."))
    preliminary = _submitted_map("Bid Precheck", process.name, ["result"])
    technical = _submitted_map("Technical Evaluation", process.name, ["raw_technical_score", "result"])
    financial = _submitted_map("Financial Evaluation", process.name, ["currency", "original_price", "arithmetic_corrections",
                             "taxes", "other_evaluated_costs", "discounts", "evaluated_price"])
    try:
        rows, supplier = rank_bids(bids, {k:v.result for k,v in preliminary.items()}, technical, financial,
                                  technical_required=bool(method.requires_technical_evaluation),
                                  financial_required=bool(method.requires_financial_evaluation),
                                  technical_weight=process.technical_weight, financial_weight=process.financial_weight,
                                  currency=process.currency)
    except (ValueError, EvaluationError) as exc:
        frappe.throw(_(str(exc)))
    summary.technical_weight = process.technical_weight
    summary.financial_weight = process.financial_weight
    summary.set("rows", rows)
    summary.recommended_supplier = supplier


def rebuild_summary(process_name):
    process = frappe.get_doc("Procurement Process", process_name)
    process.check_permission("read")
    frappe.db.get_value("Procurement Process", process.name, "name", for_update=True)
    name = frappe.db.get_value("Evaluation Summary", {"procurement_process":process.name, "docstatus":["<",2]}, "name", for_update=True)
    summary = frappe.get_doc("Evaluation Summary", name) if name else frappe.new_doc("Evaluation Summary")
    summary.check_permission("create" if summary.is_new() else "write")
    if summary.docstatus != 0:
        frappe.throw(_("A submitted evaluation summary cannot be rebuilt."))
    summary.procurement_process = process.name
    populate_summary(summary)
    summary.save()
    return summary.name

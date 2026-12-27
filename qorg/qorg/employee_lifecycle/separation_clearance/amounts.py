"""Clearance amounts are reported by currency; no implicit conversion."""
from decimal import Decimal


def outstanding_by_currency(items):
    totals = {}
    missing = 0
    count = 0
    for row in items:
        amount = Decimal(str(row.get("outstanding_amount") or 0))
        if not amount.is_finite():
            raise ValueError("Invalid clearance amount")
        if not amount:
            continue
        count += 1
        currency = str(row.get("currency") or "").strip()
        if not currency:
            missing += 1
            continue
        totals[currency] = totals.get(currency, Decimal(0)) + amount
    currency = next(iter(totals)) if len(totals) == 1 and not missing else None
    return {
        "total": float(totals[currency]) if currency else None,
        "currency": currency,
        "has_outstanding": int(bool(count)),
        "missing_currency": missing,
        "breakdown": "; ".join(f"{key}: {format(amount, 'f')}" for key, amount in sorted(totals.items())),
        "by_currency": {key: str(amount) for key, amount in sorted(totals.items())},
    }

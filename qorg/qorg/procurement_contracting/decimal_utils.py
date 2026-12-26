from decimal import Decimal, ROUND_HALF_UP

SCORE_QUANTUM = Decimal("0.0001")
MONEY_QUANTUM = Decimal("0.01")
HUNDRED = Decimal("100")


def decimal(value, field="value"):
    if value is None or value == "":
        raise ValueError(f"{field} is required")
    try:
        result = Decimal(str(value))
        if not result.is_finite():
            raise ValueError("Non-finite number")
        return result
    except Exception as exc:
        raise ValueError(f"{field} must be numeric") from exc


def score(value):
    return decimal(value).quantize(SCORE_QUANTUM, rounding=ROUND_HALF_UP)


def money(value):
    return decimal(value).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def require_exact_hundred(values, label="weights"):
    weights = [decimal(v) for v in values]
    if any(v < 0 or v > HUNDRED for v in weights):
        raise ValueError(f"{label} must be between 0 and 100%.")
    total = sum(weights, Decimal("0"))
    if total != HUNDRED:
        difference = HUNDRED - total
        raise ValueError(
            f"{label} must total exactly 100%; current total is {total}% and required difference is {difference}%"
        )
    return total

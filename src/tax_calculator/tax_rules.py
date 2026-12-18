"""Small pure functions: slab tax, surcharge rate and Indian number formatting."""

from math import inf

from src.tax_calculator.tax_year_config import SURCHARGE, Slabs


def slab_tax(income: float, slabs: Slabs) -> float:
    return sum(row["tax"] for row in slab_rows(income, slabs))


def slab_rows(income: float, slabs: Slabs) -> list[dict[str, float]]:
    """Each slab with how much of the income falls in it and the tax on that part."""
    rows, lower = [], 0.0
    for upper, rate in slabs:
        part = max(0.0, min(income, upper) - lower)
        rows.append({"from": lower, "to": None if upper == inf else upper, "rate": rate, "amount": part, "tax": part * rate})
        lower = upper
    return rows


def surcharge_rate(total_income: float, new_regime: bool) -> float:
    rate = 0.0
    for threshold, step in SURCHARGE:
        if total_income > threshold:
            rate = step
    return min(rate, 0.25) if new_regime else rate


def current_threshold(total_income: float) -> float | None:
    crossed = [t for t, _ in SURCHARGE if total_income > t]
    return crossed[-1] if crossed else None


def round_nearest_ten(amount: float) -> int:
    """Sections 288A and 288B: the last digit rounds to the nearest ten, five and above going up."""
    return int((amount + 5) // 10 * 10)


def inr(amount: float) -> str:
    """₹12,34,567 style."""
    sign = "-" if amount < 0 else ""
    digits = str(int(round(abs(amount))))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        digits = ",".join(parts + [tail])
    return f"{sign}₹{digits}"

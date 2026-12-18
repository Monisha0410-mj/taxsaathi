"""Both regimes side by side, and what would have to change for the other one to win."""

from typing import Any

from src.tax_calculator.models import TaxInputs
from src.tax_calculator.tax_engine import calculate_regime
from src.tax_calculator.tax_year_config import get_rules


def break_even_extra_deduction(inputs: TaxInputs, new_total: int, old: dict[str, Any]) -> int | None:
    """Smallest extra old-regime deduction (to the nearest ₹1,000) at which the old regime is no dearer than the new one."""
    if old["total_tax"] <= new_total:
        return 0
    ceiling = old["taxable_normal"]
    if calculate_regime(inputs, "old", ceiling)["total_tax"] > new_total:
        return None
    low, high = 0, (ceiling // 1000 + 1)
    while low < high:
        mid = (low + high) // 2
        if calculate_regime(inputs, "old", mid * 1000)["total_tax"] <= new_total:
            high = mid
        else:
            low = mid + 1
    return low * 1000


def compare(inputs: TaxInputs) -> dict[str, Any]:
    rules = get_rules(inputs.tax_year)
    new, old = calculate_regime(inputs, "new"), calculate_regime(inputs, "old")
    difference = abs(new["total_tax"] - old["total_tax"])
    better = "same" if difference == 0 else ("new" if new["total_tax"] < old["total_tax"] else "old")
    return {
        "rules": {"key": rules.key, "label": rules.label, "act": rules.act, "filed_as": rules.filed_as, "effective_from": rules.effective_from,
                  "verification": rules.verification, "verified_on": "2026-12-18", "sources": [{"url": u, "note": n} for u, n in rules.sources],
                  "notes": list(rules.notes)},
        "new": new, "old": old, "better": better, "saving": difference,
        "break_even_extra_deduction": break_even_extra_deduction(inputs, new["total_tax"], old) if better == "new" else None,
    }

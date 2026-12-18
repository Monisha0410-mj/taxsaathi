"""Which claimed exemptions and deductions are allowed, and why a claim was reduced. Nothing is assumed eligible."""

from typing import Any

from src.tax_calculator.models import TaxInputs
from src.tax_calculator.tax_year_config import RuleSet


def hra_exemption(inputs: TaxInputs, annual_basic: float, annual_hra: float) -> float:
    """Least of: HRA received, rent paid over 10% of basic, and 50% (metro) or 40% of basic."""
    if annual_hra <= 0 or inputs.rent_paid <= 0:
        return 0.0
    return max(0.0, min(annual_hra, inputs.rent_paid - 0.10 * annual_basic, (0.5 if inputs.metro else 0.4) * annual_basic))


def _line(key: str, claimed: float, allowed: float, limit: float | None, reason: str) -> dict[str, Any]:
    return {"key": key, "claimed": round(claimed), "allowed": round(allowed), "limit": limit, "reason": reason}


def validate_deductions(inputs: TaxInputs, rules: RuleSet, regime: str, annual_basic: float, income_cap: float) -> list[dict[str, Any]]:
    """Chapter VI-A style deductions. ``reason`` is a code the screen turns into a sentence:
    ok | capped | needs_old_regime | not_for_age | not_for_nri | check_conditions | limited_by_income"""
    lim, old = rules.limits, regime == "old"
    senior = inputs.age_category != "below60"
    resident = inputs.residency == "resident"
    lines: list[dict[str, Any]] = []

    def add(key: str, claimed: float, cap: float | None, old_only: bool = True, reason_if_allowed: str = "ok", eligible: bool = True, why_not: str = "") -> None:
        if claimed <= 0:
            return
        if old_only and not old:
            lines.append(_line(key, claimed, 0, cap, "needs_old_regime"))
        elif not eligible:
            lines.append(_line(key, claimed, 0, cap, why_not))
        else:
            allowed = claimed if cap is None else min(claimed, cap)
            lines.append(_line(key, claimed, allowed, cap, "capped" if allowed < claimed else reason_if_allowed))

    add("80c", inputs.ppf + inputs.lic + inputs.housing_principal + inputs.other_80c, lim["80c"])
    add("80ccd1b", inputs.nps_self, lim["80ccd1b"])
    pct = 0.14 if inputs.govt_employee else (rules.employer_nps_new if not old else 0.10)
    add("80ccd2", inputs.employer_nps, pct * annual_basic, old_only=False)
    add("80d_self", inputs.health_self, lim["80d_self_senior"] if senior else lim["80d_self"])
    add("80d_parents", inputs.health_parents, lim["80d_parents_senior"] if inputs.parents_senior else lim["80d_parents"])
    add("80e", inputs.education_loan_interest, None)
    add("80g", inputs.donations, None, reason_if_allowed="check_conditions")
    add("other", inputs.other_deductions, None, reason_if_allowed="check_conditions")
    if inputs.savings_interest > 0:
        if senior and resident:
            add("80ttb", inputs.savings_interest, lim["80ttb"])
        elif senior:
            add("80ttb", inputs.savings_interest, None, eligible=False, why_not="not_for_nri")
        else:
            add("80tta", inputs.savings_interest, lim["80tta"])

    total_allowed = sum(line["allowed"] for line in lines)
    if total_allowed > income_cap:  # deductions cannot create a loss
        scale = income_cap / total_allowed if total_allowed else 0
        for line in lines:
            if line["allowed"]:
                line["allowed"] = round(line["allowed"] * scale)
                line["reason"] = "limited_by_income"
    return lines

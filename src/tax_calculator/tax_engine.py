"""The calculation itself, for one regime. No model is involved anywhere in here."""

from dataclasses import replace
from typing import Any

from src.tax_calculator.deduction_validator import hra_exemption, validate_deductions
from src.tax_calculator.models import TaxInputs
from src.tax_calculator.tax_rules import current_threshold, round_nearest_ten, slab_rows, slab_tax, surcharge_rate
from src.tax_calculator.tax_year_config import RuleSet, get_rules

CESS = 0.04
SPECIAL_RATE_SURCHARGE_CAP = 0.15


def _slabs(rules: RuleSet, regime: str, inputs: TaxInputs):
    if regime == "new":
        return rules.new_slabs
    if inputs.residency != "resident" or inputs.age_category == "below60":
        return rules.old_slabs["general"]
    return rules.old_slabs["senior" if inputs.age_category == "60to79" else "super_senior"]


def _parts(rules: RuleSet, regime: str, inputs: TaxInputs, normal: float, stcg: float, ltcg: float, total_income: float) -> dict[str, float]:
    """Tax for given amounts of ordinary income and of the two share-gain kinds (``ltcg`` is already after its exemption)."""
    new, resident = regime == "new", inputs.residency == "resident"
    slabs = _slabs(rules, regime, inputs)
    normal_tax = slab_tax(normal, slabs)
    special_tax = stcg * (rules.gains or {}).get("stcg_rate", 0) + ltcg * (rules.gains or {}).get("ltcg_rate", 0)
    limit, top = rules.rebate_new if new else rules.rebate_old
    rebate = relief = 0.0
    if resident and total_income <= limit:
        rebate = min(top, normal_tax if new else normal_tax + special_tax)  # the new regime's rebate does not cover share-gain tax
    elif new and resident and top and normal_tax > total_income - limit:
        relief = normal_tax - (total_income - limit)  # marginal relief: never pay more than the income above the limit
    base = normal_tax - rebate - relief
    rate = surcharge_rate(total_income, new)
    surcharge = base * rate + special_tax * min(rate, SPECIAL_RATE_SURCHARGE_CAP)
    return {"normal_tax": normal_tax, "special_tax": special_tax, "rebate": rebate, "rebate_relief": relief,
            "before_surcharge": base + special_tax, "surcharge_rate": rate, "surcharge": surcharge}


def _reduce(normal: float, stcg: float, ltcg: float, excess: float) -> tuple[float, float, float]:
    cut = min(normal, excess)
    normal, excess = normal - cut, excess - cut
    cut = min(ltcg, excess)
    ltcg, excess = ltcg - cut, excess - cut
    return normal, max(0.0, stcg - excess), ltcg


def calculate_regime(inputs: TaxInputs, regime: str, extra_deductions: float = 0.0) -> dict[str, Any]:
    """Estimated tax for one regime ('old' or 'new'). ``extra_deductions`` is only used to test what-ifs on the old regime."""
    inputs.validate()
    rules = get_rules(inputs.tax_year)
    if (inputs.stcg_111a or inputs.ltcg_112a) and not rules.gains:
        raise ValueError(f"Capital gains are not supported for {rules.income_year}: the rates changed during that year and the date of sale would be needed.")
    new, resident = regime == "new", inputs.residency == "resident"
    k = 12 if inputs.salary_period == "monthly" else 1
    basic, hra, special, other_sal = (inputs.basic * k, inputs.hra * k, inputs.special_allowance * k, inputs.other_salary * k)
    gross_salary = basic + hra + special + other_sal + inputs.bonus

    hra_exempt = 0.0 if new else hra_exemption(inputs, basic, hra)
    standard = min(rules.standard_new if new else rules.standard_old, gross_salary - hra_exempt) if gross_salary else 0.0
    prof_tax = 0.0 if new else min(inputs.professional_tax, rules.limits["professional_tax"])
    salary_income = max(0.0, gross_salary - hra_exempt - max(0.0, standard) - prof_tax)

    # House property: a rented-out house earns 70% of rent after municipal tax, less its loan interest; a loss is only usable in the old regime, up to the limit.
    rent_net = max(0.0, inputs.rental_income - inputs.municipal_tax)
    house = rent_net * 0.7 - inputs.let_out_interest
    self_interest = 0.0 if new else min(inputs.home_loan_interest_self, rules.limits["home_loan_interest_self"])
    house -= self_interest
    house = max(house, -rules.limits["hp_loss_setoff"]) if not new else max(house, 0.0)
    other_sources = inputs.other_income + inputs.savings_interest
    normal_before = max(0.0, salary_income + house + inputs.business_income + other_sources)

    deductions = validate_deductions(inputs, rules, regime, basic, normal_before)
    allowed = sum(d["allowed"] for d in deductions)
    extra = min(extra_deductions, max(0.0, normal_before - allowed)) if not new else 0.0
    normal = max(0.0, normal_before - allowed - extra)

    g = rules.gains or {}
    ltcg_after_exempt = max(0.0, inputs.ltcg_112a - g.get("ltcg_exempt", 0))
    stcg = inputs.stcg_111a
    limit_free = _slabs(rules, regime, inputs)[0][0]
    shortfall = max(0.0, limit_free - normal) if resident else 0.0
    use = min(stcg, shortfall)
    stcg, shortfall = stcg - use, shortfall - use
    ltcg = max(0.0, ltcg_after_exempt - shortfall)

    total_before_round = normal + stcg + ltcg
    total_income = float(round_nearest_ten(total_before_round)) if total_before_round else 0.0
    normal += total_income - total_before_round

    parts = _parts(rules, regime, inputs, normal, stcg, ltcg, total_income)
    surcharge_relief = 0.0
    threshold = current_threshold(total_income) if parts["surcharge"] > 0 else None
    if threshold:
        n2, s2, l2 = _reduce(normal, stcg, ltcg, total_income - threshold)
        at = _parts(rules, regime, inputs, n2, s2, l2, threshold)
        surcharge_relief = max(0.0, parts["before_surcharge"] + parts["surcharge"] - (at["before_surcharge"] + at["surcharge"] + total_income - threshold))
    taxed = parts["before_surcharge"] + parts["surcharge"] - surcharge_relief
    cess = taxed * CESS
    total_tax = round_nearest_ten(taxed + cess)

    gross_income = gross_salary + inputs.rental_income + inputs.business_income + other_sources + inputs.stcg_111a + inputs.ltcg_112a
    balance = total_tax - inputs.tds - inputs.advance_tax
    return {
        "regime": regime, "tax_year": rules.key,
        "gross_salary": round(gross_salary), "gross_income": round(gross_income),
        "exemptions": {"hra": round(hra_exempt), "standard_deduction": round(max(0.0, standard)), "professional_tax": round(prof_tax),
                       "home_loan_interest_self": round(self_interest)},
        "salary_income": round(salary_income), "house_property_income": round(house), "other_income": round(other_sources),
        "deductions": deductions, "deductions_total": round(allowed + extra), "extra_deductions": round(extra),
        "taxable_income": round(total_income), "taxable_normal": round(normal),
        "special_gains_taxable": round(stcg + ltcg),
        "slabs": [row for row in slab_rows(normal, _slabs(rules, regime, inputs)) if row["amount"] > 0],
        "tax_on_income": round(parts["normal_tax"]), "tax_on_gains": round(parts["special_tax"]),
        "tax_before_rebate": round(parts["normal_tax"] + parts["special_tax"]),
        "rebate": round(parts["rebate"]), "marginal_relief_rebate": round(parts["rebate_relief"]),
        "surcharge_rate": parts["surcharge_rate"], "surcharge": round(parts["surcharge"]), "marginal_relief_surcharge": round(surcharge_relief),
        "cess": round(cess), "total_tax": total_tax,
        "monthly_tax": round(total_tax / 12),
        "tds": round(inputs.tds), "advance_tax": round(inputs.advance_tax),
        "balance": round(balance),  # positive: still to pay; negative: more paid than needed
        "effective_rate": round(total_tax / gross_income * 100, 2) if gross_income else 0.0,
    }


def with_year(inputs: TaxInputs, year: str) -> TaxInputs:
    return replace(inputs, tax_year=year)

"""Plain-language insights built from calculation results. Each insight is an English template plus the figures to put in it,
so the screen can translate the template and keep the rupee amounts exactly as the engine produced them."""

from typing import Any

from src.tax_calculator.models import TaxInputs
from src.tax_calculator.tax_rules import inr
from src.tax_calculator.tax_year_config import get_rules

CONSULT = "Consult a tax professional for your situation."
ESTIMATE_NOTE = ("This is an estimate from the figures you entered. It is not a filed return, not tax advice and not a guaranteed saving. "
                 "It does not include interest or penalties, or income and deductions you did not enter.")
REGIME_NAMES = {"new": "New Tax Regime", "old": "Old Tax Regime", "same": "Both regimes"}

# English template -> used by the screen as a translation key.
T_BETTER = "Based on what you entered, the {0} gives the lower estimated tax: {1}, against {2} under the {3}. The difference is {4}."
T_SAME = "Based on what you entered, both regimes give the same estimated tax of {0}."
T_WHY_NEW = ("The new regime has lower slab rates and a higher standard deduction but allows very few deductions. "
             "Your old-regime exemptions and deductions of {0} did not outweigh that.")
T_WHY_NEW_NONE = "The new regime has lower slab rates and a higher standard deduction, and you entered no old-regime exemptions or deductions to set against that."
T_WHY_OLD = ("The old regime lets you subtract exemptions and deductions worth {0}, and for your income that outweighs the lower rates of the new regime.")
T_BREAK_EVEN = "The old regime would start to cost less only if you had about {0} more in genuinely eligible deductions."
T_NO_BREAK_EVEN = "No extra deduction would bring the old regime below the new regime for the income you entered."
T_UNUSED = "{0}: the limit is {1} and you entered {2}. It only reduces tax if you really have qualifying payments with proof."
T_HRA = ("You entered HRA but no rent. If you pay rent, part of the HRA may be exempt in the old regime; "
         "the exempt part is the least of the HRA received, rent minus 10% of basic pay, and 50% (metro) or 40% of basic pay.")
T_MISSING = "To improve this estimate, add: {0}."
T_CHOOSE = ("Before choosing: a salaried person can usually pick a regime again each year, and your employer deducts TDS on the regime you tell them. "
            "The final choice is made when the return is filed.")
T_PROVISIONAL = "These Tax Year 2026-27 figures follow the previous year's published rates and were not read in the Income-tax Act, 2025 itself."
T_NRI = "Non-residents get no rebate for low income, and age-based slabs apply only to residents."
T_GAINS = "Share gains are taxed at special rates; the exemption on long-term gains and the shortfall rule were applied as described in the notes."


def _i(template: str, *params: str) -> dict[str, Any]:
    return {"template": template, "params": list(params)}


def build_insights(inputs: TaxInputs, result: dict[str, Any]) -> list[dict[str, Any]]:
    new, old, better = result["new"], result["old"], result["better"]
    rules = get_rules(inputs.tax_year)
    items: list[dict[str, Any]] = []
    if better == "same":
        items.append(_i(T_SAME, inr(new["total_tax"])))
    else:
        low, high = (new, old) if better == "new" else (old, new)
        items.append(_i(T_BETTER, REGIME_NAMES[better], inr(low["total_tax"]), inr(high["total_tax"]), REGIME_NAMES["old" if better == "new" else "new"], inr(result["saving"])))
        if better == "new":
            relief = old["deductions_total"] + old["exemptions"]["hra"] + old["exemptions"]["professional_tax"] + old["exemptions"]["home_loan_interest_self"]
            items.append(_i(T_WHY_NEW, inr(relief)) if relief else _i(T_WHY_NEW_NONE))
            be = result["break_even_extra_deduction"]
            items.append(_i(T_BREAK_EVEN, inr(be)) if be else _i(T_NO_BREAK_EVEN))
        else:
            items.append(_i(T_WHY_OLD, inr(old["deductions_total"] + old["exemptions"]["hra"] + old["exemptions"]["professional_tax"] + old["exemptions"]["home_loan_interest_self"])))

    entered = {d["key"]: d["claimed"] for d in old["deductions"]}
    lim, senior = rules.limits, inputs.age_category != "below60"
    for key, label, cap in (("80c", "Savings and loan-principal deduction", lim["80c"]), ("80ccd1b", "Extra pension (NPS) deduction", lim["80ccd1b"]),
                            ("80d_self", "Health insurance: you and family", lim["80d_self_senior"] if senior else lim["80d_self"]),
                            ("80d_parents", "Health insurance: parents", lim["80d_parents_senior"] if inputs.parents_senior else lim["80d_parents"])):
        if entered.get(key, 0) < cap:
            items.append(_i(T_UNUSED, label, inr(cap), inr(entered.get(key, 0))))
    if (inputs.hra > 0) and inputs.rent_paid == 0:
        items.append(_i(T_HRA))

    missing = [name for name, empty in (("rent paid (for HRA)", inputs.rent_paid == 0 and inputs.hra > 0), ("savings and insurance deductions", not old["deductions"]),
                                         ("home loan interest", inputs.home_loan_interest_self == 0), ("other income such as interest", inputs.other_income + inputs.savings_interest == 0),
                                         ("TDS already deducted", inputs.tds == 0)) if empty]
    if missing:
        items.append(_i(T_MISSING, ", ".join(missing)))
    items.append(_i(T_CHOOSE))
    if rules.verification == "provisional":
        items.append(_i(T_PROVISIONAL))
    if inputs.residency != "resident":
        items.append(_i(T_NRI))
    if inputs.stcg_111a or inputs.ltcg_112a:
        items.append(_i(T_GAINS))
    return items


def render(insight: dict[str, Any]) -> str:
    text = insight["template"]
    for i, value in enumerate(insight["params"]):
        text = text.replace("{" + str(i) + "}", value)
    return text


def summary_text(inputs: TaxInputs, result: dict[str, Any], assumptions: list[str]) -> str:
    """The facts the chat reply is written from. Every figure here comes from the engine."""
    new, old, rules = result["new"], result["old"], result["rules"]
    lines = [
        f"Tax year: {rules['label']} under the {rules['act']}.",
        f"New Tax Regime: taxable income {inr(new['taxable_income'])}, estimated tax {inr(new['total_tax'])} (about {inr(new['monthly_tax'])} a month), effective rate {new['effective_rate']}%.",
        f"Old Tax Regime: taxable income {inr(old['taxable_income'])}, estimated tax {inr(old['total_tax'])} (about {inr(old['monthly_tax'])} a month), effective rate {old['effective_rate']}%.",
    ]
    lines += [render(i) for i in build_insights(inputs, result)[:2]]
    if new["tds"] or new["advance_tax"]:
        lines.append(f"Already paid: TDS {inr(new['tds'])} and advance tax {inr(new['advance_tax'])}. Remaining under the new regime: {inr(new['balance'])}; under the old regime: {inr(old['balance'])}.")
    lines += [f"Assumption: {a}" for a in assumptions]
    return "\n".join(lines)

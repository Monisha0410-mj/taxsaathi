"""Tax engine tests. Expected figures are worked out by hand from the published slab tables (the arithmetic is written out
beside each case), not copied from the engine. They are not the Income Tax Department's own calculator results."""

import pytest

from src.tax_calculator.models import TaxInputs
from src.tax_calculator.regime_comparison import compare
from src.tax_calculator.tax_engine import calculate_regime
from src.tax_calculator.tax_rules import inr, round_nearest_ten, slab_tax, surcharge_rate
from src.tax_calculator.tax_year_config import NEW_2023, NEW_2024, NEW_2025, OLD_GENERAL, OLD_SENIOR, OLD_SUPER, RULESETS


def tax(regime="new", **kw):
    return calculate_regime(TaxInputs(**kw), regime)["total_tax"]


@pytest.mark.parametrize("income, expected", [(400_000, 0), (800_000, 20_000), (1_200_000, 60_000), (1_600_000, 120_000),
                                              (2_000_000, 200_000), (2_400_000, 300_000), (3_000_000, 480_000), (1_000_000, 40_000)])
def test_new_regime_slab_boundaries_2025(income, expected):
    assert slab_tax(income, NEW_2025) == expected


@pytest.mark.parametrize("slabs, income, expected", [
    (OLD_GENERAL, 250_000, 0), (OLD_GENERAL, 500_000, 12_500), (OLD_GENERAL, 1_000_000, 112_500), (OLD_GENERAL, 1_200_000, 172_500),
    (OLD_SENIOR, 300_000, 0), (OLD_SENIOR, 500_000, 10_000), (OLD_SENIOR, 1_000_000, 110_000),
    (OLD_SUPER, 500_000, 0), (OLD_SUPER, 1_000_000, 100_000), (OLD_SUPER, 1_200_000, 160_000),
    (NEW_2024, 300_000, 0), (NEW_2024, 700_000, 20_000), (NEW_2024, 1_000_000, 50_000), (NEW_2024, 1_500_000, 140_000),
    (NEW_2023, 600_000, 15_000), (NEW_2023, 900_000, 45_000), (NEW_2023, 1_500_000, 150_000),
])
def test_other_slab_tables(slabs, income, expected):
    assert slab_tax(income, slabs) == expected


def test_new_regime_rebate_and_marginal_relief():
    assert tax(basic=1_200_000) == 0                      # 12L - 75,000 standard = 11,25,000: tax 52,500, all rebated
    assert tax(business_income=1_200_000) == 0            # exactly at the limit
    assert tax(business_income=1_210_000) == 10_400       # tax 61,500 but only the 10,000 above the limit is payable, plus 4% cess
    assert tax(basic=1_300_000) == 26_000                 # 12,25,000 taxable: 63,750 capped at 25,000, plus cess
    r = calculate_regime(TaxInputs(basic=1_300_000), "new")
    assert (r["tax_before_rebate"], r["marginal_relief_rebate"], r["rebate"]) == (63_750, 38_750, 0)


def test_old_regime_rebate_and_no_marginal_relief():
    assert tax("old", business_income=500_000) == 0
    assert tax("old", business_income=500_010) == 13_000  # 12,502 tax + cess, rounded to ten: no relief near 5 lakh
    assert tax("old", basic=1_000_000, other_80c=150_000) == 75_400   # 10L - 50k - 1.5L = 8L: 12,500 + 60,000 = 72,500 + cess


@pytest.mark.parametrize("age, expected", [("below60", 33_800), ("60to79", 31_200), ("80plus", 20_800)])
def test_age_based_old_regime(age, expected):
    assert tax("old", business_income=600_000, age_category=age) == expected  # 32,500 / 30,000 / 20,000 plus cess


def test_new_regime_is_the_same_for_every_age():
    assert tax(basic=2_000_000, age_category="80plus") == tax(basic=2_000_000)


def test_high_income_new_regime_example():
    assert tax(basic=2_400_000) == 292_500                # 23,25,000 taxable: 2,81,250 + 4% cess
    assert tax(business_income=6_000_000) == 1_578_720    # 13,80,000 + 10% surcharge, then cess


def test_surcharge_rates_and_new_regime_cap():
    assert [surcharge_rate(x, False) for x in (5_000_000, 5_000_001, 10_000_001, 20_000_001, 50_000_001)] == [0, 0.10, 0.15, 0.25, 0.37]
    assert surcharge_rate(60_000_000, True) == 0.25 and surcharge_rate(60_000_000, False) == 0.37


def test_surcharge_marginal_relief_just_above_50_lakh():
    r = calculate_regime(TaxInputs(business_income=5_010_000), "new")
    # tax 10,83,000 + surcharge 1,08,300 is more than the 10,80,000 due at 50 lakh plus the extra 10,000; relief takes it to 10,90,000
    assert r["marginal_relief_surcharge"] == 101_300 and r["total_tax"] == 1_133_600


def test_deductions_are_checked_against_limits_and_regime():
    old = calculate_regime(TaxInputs(basic=1_500_000, ppf=100_000, lic=100_000, nps_self=80_000, health_self=40_000), "old")
    lines = {d["key"]: d for d in old["deductions"]}
    assert (lines["80c"]["allowed"], lines["80c"]["reason"]) == (150_000, "capped")
    assert lines["80ccd1b"]["allowed"] == 50_000 and lines["80d_self"]["allowed"] == 25_000
    new = calculate_regime(TaxInputs(basic=1_500_000, ppf=100_000, lic=100_000, nps_self=80_000), "new")
    assert all(d["allowed"] == 0 and d["reason"] == "needs_old_regime" for d in new["deductions"])


def test_senior_health_limit_and_savings_interest():
    r = calculate_regime(TaxInputs(basic=1_000_000, age_category="60to79", health_self=60_000, savings_interest=80_000), "old")
    lines = {d["key"]: d["allowed"] for d in r["deductions"]}
    assert lines["80d_self"] == 50_000 and lines["80ttb"] == 50_000 and "80tta" not in lines
    young = {d["key"]: d["allowed"] for d in calculate_regime(TaxInputs(basic=1_000_000, savings_interest=80_000), "old")["deductions"]}
    assert young["80tta"] == 10_000


def test_employer_nps_is_allowed_in_new_regime_up_to_14_percent_of_basic():
    r = calculate_regime(TaxInputs(basic=1_000_000, employer_nps=200_000), "new")
    assert r["deductions_total"] == 140_000


def test_hra_exemption_and_monthly_input():
    r = calculate_regime(TaxInputs(basic=600_000, hra=300_000, rent_paid=360_000), "old")
    assert r["exemptions"]["hra"] == 240_000          # least of 3,00,000 / 3,60,000 - 60,000 / 40% x 6,00,000
    metro = calculate_regime(TaxInputs(basic=600_000, hra=300_000, rent_paid=360_000, metro=True), "old")
    assert metro["exemptions"]["hra"] == 300_000
    monthly = calculate_regime(TaxInputs(basic=50_000, hra=25_000, rent_paid=360_000, salary_period="monthly"), "old")
    assert monthly["gross_salary"] == 900_000
    assert calculate_regime(TaxInputs(basic=600_000, hra=300_000), "new")["exemptions"]["hra"] == 0  # no HRA exemption in the new regime


def test_salary_ctc_and_taxable_are_separate_figures():
    r = calculate_regime(TaxInputs(basic=600_000, hra=300_000, special_allowance=100_000, bonus=100_000, rent_paid=360_000), "old")
    assert r["gross_salary"] == 1_100_000 and r["salary_income"] == 1_100_000 - 240_000 - 50_000


def test_multiple_income_sources():
    r = calculate_regime(TaxInputs(basic=1_500_000, savings_interest=0, other_income=50_000, rental_income=240_000), "new")
    # salary 14,25,000 + rent 2,40,000 x 70% = 1,68,000 + interest 50,000 = 16,43,000; tax 1,28,600 + cess
    assert r["taxable_income"] == 1_643_000 and r["total_tax"] == 133_740


def test_home_loan_interest_old_regime_only_and_loss_limit():
    old = calculate_regime(TaxInputs(basic=1_500_000, home_loan_interest_self=350_000), "old")
    assert old["exemptions"]["home_loan_interest_self"] == 200_000 and old["house_property_income"] == -200_000
    assert calculate_regime(TaxInputs(basic=1_500_000, home_loan_interest_self=350_000), "new")["house_property_income"] == 0
    let_out = calculate_regime(TaxInputs(basic=1_500_000, rental_income=240_000, let_out_interest=600_000), "old")
    assert let_out["house_property_income"] == -200_000   # set-off capped even though the loss is 4,32,000


def test_capital_gains_special_rates_and_exemption():
    r = calculate_regime(TaxInputs(basic=1_000_000, stcg_111a=100_000, ltcg_112a=300_000), "new")
    # ordinary 9,25,000 tax 32,500, rebated (total income 12,00,000); gains: 20,000 + 12.5% x 1,75,000 = 41,875; plus cess
    assert r["taxable_income"] == 1_200_000 and r["rebate"] == 32_500 and r["total_tax"] == 43_550
    assert tax(ltcg_112a=125_000) == 0                    # inside the yearly exemption


def test_basic_exemption_shortfall_is_used_against_gains():
    assert tax(stcg_111a=300_000) == 0                    # nothing else earned: 4 lakh unused exemption covers it
    assert tax(stcg_111a=500_000) == 20_800               # 1 lakh left after the shortfall x 20%, plus cess
    assert tax(stcg_111a=500_000, residency="non_resident") == 104_000   # no shortfall relief for non-residents: 5,00,000 x 20% + cess


def test_non_resident_gets_no_rebate():
    assert tax(basic=800_000) == 0 and tax(basic=800_000, residency="non_resident") == 16_900   # 7.25L: 16,250 + cess


def test_tds_and_advance_tax_adjust_what_is_left_to_pay():
    r = calculate_regime(TaxInputs(basic=1_300_000, tds=20_000, advance_tax=3_000), "new")
    assert (r["total_tax"], r["balance"]) == (26_000, 3_000)
    assert calculate_regime(TaxInputs(basic=1_300_000, tds=30_000), "new")["balance"] == -4_000


def test_other_tax_years_use_their_own_rules():
    assert tax(basic=800_000, tax_year="2023-24") == 31_200   # 7.5L: 15,000 + 15,000 = 30,000 + cess
    assert tax(basic=800_000, tax_year="2024-25") == 23_400   # 7.25L: 22,500 + cess, no relief as 25,000 above the limit exceeds the tax
    assert tax(basic=750_000, tax_year="2024-25") == 0        # 6.75L is within the rebate
    assert tax(basic=1_200_000, tax_year="2025-26") == tax(basic=1_200_000, tax_year="2026-27")
    assert tax(basic=1_000_000, tax_year="2023-24") != tax(basic=1_000_000, tax_year="2025-26")


def test_unsupported_years_and_gains_are_refused_not_guessed():
    with pytest.raises(ValueError, match="verified"):
        calculate_regime(TaxInputs(tax_year="2022-23", basic=1), "new")
    with pytest.raises(ValueError, match="Capital gains"):
        calculate_regime(TaxInputs(tax_year="2024-25", stcg_111a=1_000), "new")


def test_every_year_records_where_its_rules_came_from():
    for rules in RULESETS.values():
        assert rules.sources and rules.verification in {"official", "secondary", "provisional"} and rules.act
    assert RULESETS["2026-27"].act == "Income-tax Act, 2025" and RULESETS["2025-26"].act == "Income-tax Act, 1961"


@pytest.mark.parametrize("bad", [{"basic": -1}, {"age_category": "teen"}, {"residency": "mars"}, {"basic": 10**15}, {"tds": float("nan")}, {"basic": "lots"}])
def test_bad_numbers_are_rejected(bad):
    with pytest.raises(ValueError):
        calculate_regime(TaxInputs(**bad), "new")


def test_rounding():
    assert [round_nearest_ten(x) for x in (14, 15, 0, 25_004, 25_005)] == [10, 20, 0, 25_000, 25_010]
    assert inr(1234567) == "₹12,34,567" and inr(999) == "₹999" and inr(100000) == "₹1,00,000" and inr(-4000) == "-₹4,000"


def test_comparison_picks_the_cheaper_regime_and_explains_the_gap():
    result = compare(TaxInputs(basic=1_000_000, other_80c=150_000, health_self=25_000, nps_self=50_000))
    assert result["better"] == "new" and result["new"]["total_tax"] == 0 and result["old"]["total_tax"] == 59_800
    assert result["saving"] == 59_800 and result["break_even_extra_deduction"] > 0
    heavy = compare(TaxInputs(basic=1_500_000, other_80c=150_000, nps_self=50_000, health_self=25_000, health_parents=50_000, parents_senior=True,
                              education_loan_interest=500_000, home_loan_interest_self=200_000))
    assert heavy["better"] == "old" and heavy["old"]["total_tax"] == 0 and heavy["saving"] == 97_500
    assert compare(TaxInputs())["better"] == "same"


def test_break_even_really_makes_old_regime_match():
    base = TaxInputs(basic=1_800_000, other_80c=150_000)
    result = compare(base)
    extra = result["break_even_extra_deduction"]
    assert result["better"] == "new" and extra
    assert calculate_regime(base, "old", extra)["total_tax"] <= result["new"]["total_tax"] < calculate_regime(base, "old", extra - 1000)["total_tax"]


def test_estimates_never_depend_on_a_model():
    import src.tax_calculator as package, pathlib
    for path in pathlib.Path(package.__file__).parent.glob("*.py"):
        assert "groq" not in path.read_text(encoding="utf-8").lower(), path.name

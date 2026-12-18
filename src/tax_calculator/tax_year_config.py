"""Versioned rules, one entry per year, each with where it came from and how far it was checked.

Verification levels:
  official   - read on an incometax.gov.in page (see ``sources``)
  secondary  - agreed by several published tax guides, but the official page could not be read
  provisional- Tax Year 2026-27 under the Income-tax Act, 2025: reported unchanged by the press, not read in the Act itself
Nothing here is guessed: a year or figure that could not be checked is not offered (see UNSUPPORTED_YEARS).
"""

from dataclasses import dataclass, field
from math import inf

INCOMETAX_HELP = "https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-1"
INCOMETAX_HELP_3 = "https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-3"
BUDGET_2026_NEWS = "https://scroll.in/latest/1090410/scroll_in"
VERIFIED_ON = "2026-12-18"

# (upper limit, rate) - the rate applies to income above the previous limit and up to this one.
Slabs = tuple[tuple[float, float], ...]

OLD_GENERAL: Slabs = ((250_000, 0.0), (500_000, 0.05), (1_000_000, 0.20), (inf, 0.30))
OLD_SENIOR: Slabs = ((300_000, 0.0), (500_000, 0.05), (1_000_000, 0.20), (inf, 0.30))
OLD_SUPER: Slabs = ((500_000, 0.0), (1_000_000, 0.20), (inf, 0.30))
NEW_2025: Slabs = ((400_000, 0.0), (800_000, 0.05), (1_200_000, 0.10), (1_600_000, 0.15), (2_000_000, 0.20), (2_400_000, 0.25), (inf, 0.30))
NEW_2024: Slabs = ((300_000, 0.0), (700_000, 0.05), (1_000_000, 0.10), (1_200_000, 0.15), (1_500_000, 0.20), (inf, 0.30))
NEW_2023: Slabs = ((300_000, 0.0), (600_000, 0.05), (900_000, 0.10), (1_200_000, 0.15), (1_500_000, 0.20), (inf, 0.30))
SURCHARGE: tuple[tuple[float, float], ...] = ((5_000_000, 0.10), (10_000_000, 0.15), (20_000_000, 0.25), (50_000_000, 0.37))


@dataclass(frozen=True)
class RuleSet:
    key: str                      # "2025-26"
    label: str                    # shown to the user
    income_year: str              # "FY 2025-26" or "Tax Year 2026-27"
    filed_as: str                 # "Assessment Year 2026-27" or "Tax Year 2026-27"
    act: str
    effective_from: str
    verification: str             # official | secondary | provisional
    sources: tuple[tuple[str, str], ...]
    new_slabs: Slabs
    old_slabs: dict[str, Slabs]
    rebate_new: tuple[float, float]   # (income limit, maximum rebate)
    rebate_old: tuple[float, float]
    standard_new: float
    standard_old: float
    employer_nps_new: float           # share of basic pay allowed under the new regime
    gains: dict[str, float] | None    # None when the year's gains rules are not supported
    limits: dict[str, float] = field(default_factory=lambda: {
        "80c": 150_000, "80ccd1b": 50_000, "80d_self": 25_000, "80d_self_senior": 50_000,
        "80d_parents": 25_000, "80d_parents_senior": 50_000, "80tta": 10_000, "80ttb": 50_000,
        "home_loan_interest_self": 200_000, "hp_loss_setoff": 200_000, "professional_tax": 2_500,
    })
    notes: tuple[str, ...] = ()


def _years() -> dict[str, RuleSet]:
    old = {"general": OLD_GENERAL, "senior": OLD_SENIOR, "super_senior": OLD_SUPER}
    gains_now = {"stcg_rate": 0.20, "ltcg_rate": 0.125, "ltcg_exempt": 125_000}
    gains_2023 = {"stcg_rate": 0.15, "ltcg_rate": 0.10, "ltcg_exempt": 100_000}
    return {
        "2026-27": RuleSet(
            "2026-27", "Tax Year 2026-27 (income earned 1 Apr 2026 - 31 Mar 2027)", "Tax Year 2026-27", "Tax Year 2026-27",
            "Income-tax Act, 2025", "2026-04-01", "provisional",
            ((BUDGET_2026_NEWS, "Press report: Budget 2026 left the slabs unchanged and the new Act starts 1 April 2026"),
             (INCOMETAX_HELP, "Official slab table for the previous year, which the press says continues unchanged")),
            NEW_2025, old, (1_200_000, 60_000), (500_000, 12_500), 75_000, 50_000, 0.14, gains_now,
            notes=("These figures match the previous year, as reported for Budget 2026. They were not read in the Income-tax Act, 2025 itself, "
                   "and section numbers in that Act differ from the 1961 Act, so deductions are named, not numbered.",)),
        "2025-26": RuleSet(
            "2025-26", "FY 2025-26 (Assessment Year 2026-27)", "FY 2025-26", "Assessment Year 2026-27",
            "Income-tax Act, 1961", "2025-04-01", "official",
            ((INCOMETAX_HELP, "Slabs, rebate and surcharge for AY 2026-27, page last updated 09-Jul-2026"),),
            NEW_2025, old, (1_200_000, 60_000), (500_000, 12_500), 75_000, 50_000, 0.14, gains_now,
            notes=("Slabs, rebate, surcharge and deduction limits were read on the Income Tax Department page. "
                   "The standard deduction and capital-gains rates come from published tax guides.",)),
        "2024-25": RuleSet(
            "2024-25", "FY 2024-25 (Assessment Year 2025-26)", "FY 2024-25", "Assessment Year 2025-26",
            "Income-tax Act, 1961", "2024-04-01", "secondary",
            ((INCOMETAX_HELP_3, "New-regime slabs for AY 2025-26 (the page is titled a demo and its rebate figure disagrees with the guides)"),),
            NEW_2024, old, (700_000, 25_000), (500_000, 12_500), 75_000, 50_000, 0.14, None,
            notes=("The rebate of ₹25,000 and the ₹75,000 standard deduction come from published tax guides; the Department page was unclear. "
                   "Capital gains are not supported for this year because the rates changed on 23 July 2024.",)),
        "2023-24": RuleSet(
            "2023-24", "FY 2023-24 (Assessment Year 2024-25)", "FY 2023-24", "Assessment Year 2024-25",
            "Income-tax Act, 1961", "2023-04-01", "secondary",
            (("https://www.taxmann.com/post/blog/income-tax-slab-rates/", "Published guide; the Department page for this year could not be read"),),
            NEW_2023, old, (700_000, 25_000), (500_000, 12_500), 50_000, 50_000, 0.10, gains_2023,
            notes=("Checked only against published tax guides, not the Department's own page.",)),
    }


RULESETS = _years()
DEFAULT_YEAR = "2026-27"
UNSUPPORTED_YEARS = {
    "2022-23": "Not offered yet: the old-regime-default rules for this year were not verified against an official source.",
    "2021-22": "Not offered yet: the rules for this year were not verified against an official source.",
}


def get_rules(year: str) -> RuleSet:
    if year in RULESETS:
        return RULESETS[year]
    raise ValueError(UNSUPPORTED_YEARS.get(year, "Choose one of the supported tax years."))

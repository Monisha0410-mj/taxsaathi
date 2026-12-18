"""What a person tells the calculator. Every money field is a yearly rupee amount unless noted."""

from dataclasses import dataclass, fields

from src.tax_calculator.tax_year_config import DEFAULT_YEAR

AGES = ("below60", "60to79", "80plus")
RESIDENCY = ("resident", "non_resident")
PERIODS = ("annual", "monthly")
MAX_AMOUNT = 100_000_000_000  # ₹10,000 crore: a sanity limit, not a tax rule


@dataclass
class TaxInputs:
    tax_year: str = DEFAULT_YEAR
    age_category: str = "below60"
    residency: str = "resident"
    salary_period: str = "annual"   # applies to basic, hra, special_allowance and other_salary
    basic: float = 0.0              # basic pay including dearness allowance
    hra: float = 0.0                # house rent allowance received
    special_allowance: float = 0.0
    other_salary: float = 0.0
    bonus: float = 0.0              # yearly bonus and incentives
    other_income: float = 0.0
    savings_interest: float = 0.0   # bank interest
    rent_paid: float = 0.0          # yearly rent you pay
    metro: bool = False
    rental_income: float = 0.0      # yearly rent received, before any deduction
    municipal_tax: float = 0.0
    let_out_interest: float = 0.0   # home loan interest on a rented-out house
    business_income: float = 0.0    # net profit
    stcg_111a: float = 0.0          # short-term gain on listed shares or equity funds
    ltcg_112a: float = 0.0          # long-term gain on listed shares or equity funds
    home_loan_interest_self: float = 0.0
    housing_principal: float = 0.0
    ppf: float = 0.0
    lic: float = 0.0
    other_80c: float = 0.0
    nps_self: float = 0.0
    employer_nps: float = 0.0
    govt_employee: bool = False
    health_self: float = 0.0
    health_parents: float = 0.0
    parents_senior: bool = False
    education_loan_interest: float = 0.0
    donations: float = 0.0          # the deductible amount after the donation's own rule
    other_deductions: float = 0.0
    professional_tax: float = 0.0
    tds: float = 0.0
    advance_tax: float = 0.0

    @classmethod
    def from_dict(cls, data: dict) -> "TaxInputs":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})

    def validate(self) -> None:
        if self.age_category not in AGES:
            raise ValueError("Choose an age category.")
        if self.residency not in RESIDENCY:
            raise ValueError("Choose resident or non-resident.")
        if self.salary_period not in PERIODS:
            raise ValueError("Choose monthly or annual salary.")
        for f in fields(self):
            value = getattr(self, f.name)
            if f.type is float or f.type == "float":
                if not isinstance(value, (int, float)) or isinstance(value, bool) or value != value:
                    raise ValueError("Enter numbers only.")
                if value < 0:
                    raise ValueError("Amounts cannot be negative.")
                if value > MAX_AMOUNT:
                    raise ValueError("That amount is too large.")

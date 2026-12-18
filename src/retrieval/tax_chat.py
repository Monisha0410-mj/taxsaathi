"""Ask TaxSaathi meets the calculator.

A message that asks for a person's own tax is read here with plain pattern matching (no model), the figures it contains are
passed to the Python tax engine, and the model is only allowed to explain the engine's result in words. Anything missing is asked
for, never invented. Nothing from these exchanges is saved to the history.
"""

import re
from typing import Any

from src.retrieval import generator
from src.retrieval.config import get_groq_api_key
from src.retrieval.conversation import LAKH, clean_history
from src.retrieval.languages import message
from src.tax_calculator.models import TaxInputs
from src.tax_calculator.regime_comparison import compare
from src.tax_calculator.tax_explainer import CONSULT, ESTIMATE_NOTE, build_insights, render, summary_text
from src.tax_calculator.tax_rules import inr
from src.tax_calculator.tax_year_config import DEFAULT_YEAR, RULESETS, UNSUPPORTED_YEARS

CALC_MARK = "Worked out by TaxSaathi's tax calculator"
CRORE = "करोड़|ಕೋಟಿ|కోట్|கோடி|കോടി"
AMOUNT = re.compile(rf"(?:₹|rs\.?|inr)?\s*(?<![a-z\d.,])(\d[\d,]*(?:\.\d+)?)\s*(crores?|cr|lakhs?|lacs?|lpa|k|thousand|l|{LAKH}|{CRORE})?(?![a-z])", re.I)
MONTHLY = re.compile(r"per\s*month|a\s*month|monthly|/\s*month|every\s*month|\bpm\b|हर\s*महीने|प्रति\s*माह|मासिक|ತಿಂಗಳಿಗೆ|నెలకు|மாதம்|മാസം", re.I)
SPLIT = re.compile(r"\.(?!\d)|[;?\n]|,(?!\d)|\band\b|\bwith\b|\bplus\b|और|ಮತ್ತು|మరియు|மற்றும்|ഒപ്പം")
YEAR = re.compile(r"(fy|f\.y\.|ay|a\.y\.|tax year|assessment year)?\s*(20\d\d)\s*[-–/]\s*(\d{2,4})", re.I)
TAX_WORDS = re.compile(r"\btax|taxable|regime|\btds\b|rebate|टैक्स|कर\b|ತೆರಿಗೆ|పన్ను|வரி|നികുതി", re.I)
EARN_WORDS = re.compile(r"salary|ctc|\bearn|income|package|\blpa\b|\bpaid\b|सैलरी|वेतन|आय|ಸಂಬಳ|ಗಳಿಸ|జీతం|சம்பளம்|ശമ്പളം", re.I)
ASK_WORDS = re.compile(r"calculat|comput|how much|\bpay\b|estimate|work out|liability|\bmy\b|\bi\b|\bme\b|compare|better|which|कितना|ಎಷ್ಟು|ఎంత|எவ்வளவு|എത്ര|चुन|ಆರಿಸ|ఎంచుకో|தேர்வு|തിരഞ്ഞെടുക്ക", re.I)
ASK_FOR_DETAILS = re.compile(r"which\s+(?:regime|is\s+better|one)|better\s+for\s+(?:me|my)|compare\s+(?:both|the)\s+regimes?|calculate\s+my|how\s+much\s+tax|my\s+(?:taxable|tax)\b|tax\s+will\s+i", re.I)
SECTION = re.compile(r"\b80\s?(?:ccd\s?\(?1b\)?|ccd|c|d|e|g|tta|ttb)\b", re.I)
UNITS = {"crore": 1e7, "crores": 1e7, "cr": 1e7, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "lpa": 1e5, "l": 1e5, "k": 1e3, "thousand": 1e3}

FIELD_RULES: list[tuple[str, str | None, re.Pattern]] = [
    ("tds", None, re.compile(r"\btds\b|tax\s+deducted|already\s+paid", re.I)),
    ("advance_tax", None, re.compile(r"advance\s+tax", re.I)),
    ("education_loan_interest", None, re.compile(r"education(?:al)?\s+loan", re.I)),
    ("home_loan_interest_self", None, re.compile(r"home\s+loan|housing\s+loan|loan\s+interest", re.I)),
    ("employer_nps", None, re.compile(r"employer.{0,20}nps|nps.{0,20}employer", re.I)),
    ("nps_self", None, re.compile(r"\bnps\b|national\s+pension|\bs80ccd1b\b", re.I)),
    ("health_parents", None, re.compile(r"(?:health|mediclaim|insurance).{0,40}parents?|parents?.{0,40}(?:health|mediclaim|insurance)", re.I)),
    ("health_self", None, re.compile(r"health|mediclaim|\bs80d\b|medical\s+insurance", re.I)),
    ("ppf", None, re.compile(r"\bppf\b", re.I)),
    ("lic", None, re.compile(r"\blic\b|life\s+insurance", re.I)),
    ("other_80c", None, re.compile(r"\bs80c\b|elss|\bepf\b|provident|tax.?saving|investments?", re.I)),
    ("hra", None, re.compile(r"\bhra\b|house\s+rent\s+allowance", re.I)),
    ("rental_income", None, re.compile(r"rental\s+income|rent\s+received|tenant|rent\s+i\s+(?:get|receive)", re.I)),
    ("rent_paid", None, re.compile(r"\brent\b", re.I)),
    ("bonus", None, re.compile(r"bonus|incentive", re.I)),
    ("savings_interest", None, re.compile(r"(?<!loan )\binterest\b|\bfd\b|savings\s+account", re.I)),
    ("donations", None, re.compile(r"donat", re.I)),
    ("basic", None, re.compile(r"\bbasic\b", re.I)),
    ("salary", None, EARN_WORDS),
]
ANNUAL_ONLY = {"tds", "advance_tax"}  # given as yearly totals even if the sentence has "per month" elsewhere


def _value(match: re.Match) -> float:
    number = float(match.group(1).replace(",", ""))
    unit = (match.group(2) or "").lower()
    if unit in UNITS:
        return number * UNITS[unit]
    if unit and re.fullmatch(LAKH, unit):
        return number * 1e5
    if unit and re.fullmatch(CRORE, unit):
        return number * 1e7
    return number


def extract_facts(text: str) -> dict[str, Any]:
    """Pull whatever figures a message states. Nothing is filled in for what it does not say."""
    facts: dict[str, Any] = {}
    lowered = text.lower()
    text = SECTION.sub(lambda m: "s" + re.sub(r"\W", "", m.group(0)).lower(), text)  # "80C" -> "s80c", so it is not read as an amount
    text = re.sub(r"\brs\.", "rs", text, flags=re.I)
    specific = [(field, pattern) for field, _, pattern in FIELD_RULES if field != "salary"]
    priority = {field: -i for i, (field, _) in enumerate(specific)}  # on a tie the earlier rule wins
    for clause in SPLIT.split(text):
        amounts = [m for m in AMOUNT.finditer(clause) if not YEAR.search(clause[max(0, m.start() - 1):m.end() + 4])]
        for i, m in enumerate(amounts):
            before = clause[(amounts[i - 1].end() if i else 0):m.start()]
            after = clause[m.end():(amounts[i + 1].start() if i + 1 < len(amounts) else len(clause))]
            near = [(hit.end(), priority[field], field) for field, pattern in specific for hit in pattern.finditer(before)]
            field = max(near)[2] if near else None  # the keyword closest before the amount
            if field is None and EARN_WORDS.search(before):
                field = "salary"
            if field is None:
                far = [(hit.start(), -priority[field], field) for field, pattern in specific for hit in pattern.finditer(after)]
                field = min(far)[2] if far else ("salary" if EARN_WORDS.search(after) else None)
            if field is None:
                continue
            value = _value(m)
            if value < 1000 and not m.group(2):
                continue  # an age or a section number, not a rupee amount
            monthly = bool(MONTHLY.search(after) or (i == 0 and MONTHLY.search(before))) and field not in ANNUAL_ONLY
            facts[field] = value * (12 if monthly else 1)
            if field == "salary" and re.search(r"\bctc\b", before + after, re.I):
                facts["is_ctc"] = True
    if "salary" not in facts and "basic" not in facts and "ctc" not in lowered:
        sole = [m for m in AMOUNT.finditer(text) if _value(m) >= 10_000 and not YEAR.search(text[max(0, m.start() - 1):m.end() + 4])]
        if len(sole) == 1:
            facts["salary"] = _value(sole[0]) * (12 if MONTHLY.search(text) else 1)
    if re.search(r"super\s+senior|very\s+senior|80\s*\+|above\s+80", lowered):
        facts["age_category"] = "80plus"
    elif re.search(r"senior\s+citizen|\bsenior\b|pensioner|वरिष्ठ", lowered):
        facts["age_category"] = "60to79"
    else:
        age = re.search(r"\b(\d{2})\s*(?:years?|yrs?|year[- ]old|साल|वर्ष)|\bage[d]?\s*(?:is\s*)?(\d{2})\b|\bi\s*am\s*(\d{2})\b", lowered)
        if age:
            years = int(next(g for g in age.groups() if g))
            if 18 <= years < 110:
                facts["age_category"] = "80plus" if years >= 80 else ("60to79" if years >= 60 else "below60")
    if re.search(r"\bnri\b|non[- ]resident", lowered):
        facts["residency"] = "non_resident"
    if re.search(r"parents?.{0,25}senior|senior.{0,25}parents?", lowered):
        facts["parents_senior"] = True
    if re.search(r"\bmetro\b|delhi|mumbai|kolkata|chennai", lowered):
        facts["metro"] = True
    if re.search(r"government\s+employee|govt\.?\s+employee|central\s+government", lowered):
        facts["govt_employee"] = True
    year = YEAR.search(text)
    if year:
        start = int(year.group(2)) - (1 if (year.group(1) or "").lower().replace(".", "") in {"ay", "assessment year"} else 0)
        facts["tax_year"] = f"{start}-{str(start + 1)[-2:]}"
    return facts


def wants_calculation(query: str, facts: dict[str, Any], personal_hit: bool, follow_up: bool) -> bool:
    if follow_up and facts:
        return True
    if "salary" in facts or "basic" in facts or facts.get("is_ctc"):
        return bool(personal_hit or (TAX_WORDS.search(query) and ASK_WORDS.search(query)))
    return False


def _previous_facts(context: dict[str, Any] | None) -> tuple[dict[str, Any], bool]:
    merged: dict[str, Any] = {}
    seen = False
    for turn in clean_history(context):
        merged.update(extract_facts(turn["question"]))
    # clean_history shortens answers, so look for the marker in the full text
    for turn in (context or {}).get("history") or []:
        if isinstance(turn, dict) and "Income Tax Calculator" in str(turn.get("answer") or ""):
            seen = True
    return merged, seen


def _build_inputs(facts: dict[str, Any]) -> tuple[TaxInputs, list[str]]:
    known = {f for f in TaxInputs.__dataclass_fields__}
    values = {k: v for k, v in facts.items() if k in known}
    salary = facts.get("salary", 0.0)
    values["basic"] = values.get("basic", 0.0) + salary if "salary" in facts else values.get("basic", 0.0)
    values["tax_year"] = facts.get("tax_year", DEFAULT_YEAR)
    inputs = TaxInputs(**values)
    assumptions = [f"Your salary of {inr(inputs.basic + inputs.hra + inputs.bonus)} a year was treated as gross taxable salary, with no split into HRA or allowances."
                   if inputs.hra == 0 else "Salary components were used as you gave them."]
    assumptions.append("Age was not given, so under 60 was assumed (age changes only the old regime)." if "age_category" not in facts else "Age category: as you said.")
    assumptions.append("A resident Indian was assumed." if "residency" not in facts else "Residency: as you said.")
    if inputs.tax_year == DEFAULT_YEAR and "tax_year" not in facts:
        assumptions.append("The current year, Tax Year 2026-27, was used.")
    given = [k for k in ("other_80c", "ppf", "lic", "nps_self", "health_self", "health_parents", "home_loan_interest_self", "hra", "rent_paid") if k in facts]
    assumptions.append("No deductions or exemptions were assumed in the old regime beyond what you stated." if not given else "Deductions were limited to the legal caps and only counted in the old regime.")
    if not inputs.tds:
        assumptions.append("No TDS or advance tax was given.")
    return inputs, assumptions


def _table(result: dict[str, Any]) -> str:
    new, old = result["new"], result["old"]
    rows = [("Taxable income", "taxable_income"), ("Estimated tax with cess", "total_tax"), ("About per month", "monthly_tax")]
    lines = ["| | New Tax Regime | Old Tax Regime |", "|---|---|---|"]
    lines += [f"| {name} | {inr(new[key])} | {inr(old[key])} |" for name, key in rows]
    lines.append(f"| Effective rate | {new['effective_rate']}% | {old['effective_rate']}% |")
    if new["tds"] or new["advance_tax"]:
        lines.append(f"| Still to pay (minus means excess paid) | {inr(new['balance'])} | {inr(old['balance'])} |")
    return "\n".join(lines)


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def explain(facts_text: str) -> str | None:
    """The model may put the engine's result into words, using only the figures it was given."""
    key = get_groq_api_key()
    if not key:
        return None
    system = ("You explain an income-tax estimate that a calculator has already worked out. Use ONLY the figures in the facts, copied exactly. "
              "Never calculate, round, add or invent any number, rate, limit or rule. Do not recommend buying any product or investment. "
              "Do not promise savings. Write 3 to 5 short sentences in simple English, no headings, no tables.")
    options = {"reasoning_effort": "low"} if generator.GROQ_MODEL.startswith("openai/gpt-oss") else {}
    try:
        reply = generator.Groq(api_key=key).chat.completions.create(
            model=generator.GROQ_MODEL, temperature=0.2, max_completion_tokens=500,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": facts_text}], **options)
        text = (reply.choices[0].message.content or "").strip()
    except Exception:
        return None
    allowed = _numbers(facts_text) | {"4", "12", "1", "2", "3", "5", "10", "100"}
    if not text or not _numbers(text) <= allowed or re.search(r"\b(?:buy|purchase)\b|guarantee", text, re.I):
        return None
    return text


CTC_TEXT = ("**CTC is not your taxable income.** Cost to company (CTC) is what your employer spends on you in a year. "
            "Your gross salary is what is paid to you: basic pay, HRA, allowances and bonus. Some CTC parts, such as the employer's share of provident fund "
            "or gratuity, are not part of the salary you receive. Your taxable salary is the gross salary minus the exemptions and standard deduction that apply, "
            "and then deductions come off to reach your taxable income.\n\n"
            "To work it out, tell me your yearly **basic pay**, **HRA**, other allowances and bonus (or monthly figures), and whether you pay rent. "
            "I will not assume them. The Income Tax Calculator in the sidebar lets you enter every component.")
ASK_TEXT = ("I can work this out with the Income Tax Calculator, but I need your **yearly or monthly salary**. "
            "You can also tell me your age, any HRA or rent, savings you claim (80C), health insurance, home loan interest and TDS already paid, "
            "and I will include them. I will not guess any of these.")


def _finish(body: str, language: str, prefill: dict[str, Any] | None = None) -> dict[str, Any]:
    from src.retrieval.guardrails import in_language  # imported here: guardrails imports this module
    body = f"{body}\n\n*{ESTIMATE_NOTE}*" if prefill is not None else body
    _, consult = generator.notices(language)
    answer = f"{body}\n\n---\n\n*{CALC_MARK}, not by the AI model.*\n\n**{consult}**"
    if language != "en":
        answer = in_language(answer, language)
    result: dict[str, Any] = {"status": "ok", "answer": answer, "sources": [], "private": True}
    if prefill is not None:
        result["calculation"] = prefill
    return result


def respond(query: str, context: dict[str, Any] | None, language: str, personal_hit: bool) -> dict[str, Any] | None:
    """A calculation, a request for missing details, or None when this is an ordinary question."""
    new_facts = extract_facts(query)
    earlier, follow_up = _previous_facts(context)
    if not wants_calculation(query, new_facts, personal_hit, follow_up):
        if personal_hit and ASK_FOR_DETAILS.search(query) and not earlier.get("salary"):
            return _finish(ASK_TEXT, language)
        return None
    facts = {**earlier, **new_facts}
    if "salary" in new_facts and not new_facts.get("is_ctc"):
        facts.pop("is_ctc", None)  # a stated salary replaces an earlier CTC figure
    if facts.get("is_ctc") and "basic" in facts:
        facts.pop("salary", None)  # CTC is not income: only the pay components are taxed
    if facts.get("tax_year") and facts["tax_year"] not in RULESETS:
        known = ", ".join(r.income_year for r in RULESETS.values())
        return _finish(UNSUPPORTED_YEARS.get(facts["tax_year"], "That tax year is not available.") + f" I can calculate: {known}.", language)
    if facts.get("is_ctc") and "basic" not in facts:
        return _finish(CTC_TEXT, language)
    if "salary" not in facts and "basic" not in facts:
        return _finish(ASK_TEXT, language)
    inputs, assumptions = _build_inputs(facts)
    try:
        result = compare(inputs)
    except ValueError as error:
        return _finish(str(error), language)
    insights = [render(i) for i in build_insights(inputs, result)[:3]]
    facts_text = summary_text(inputs, result, assumptions)
    words = explain(facts_text) or "\n\n".join(insights[:2])
    missing = [name for key, name in (("age_category", "your age"), ("hra", "HRA and rent"), ("other_80c", "savings you claim (80C)"), ("health_self", "health insurance"),
                                      ("home_loan_interest_self", "home loan interest"), ("tds", "TDS already deducted")) if key not in facts]
    body = (f"**Estimated tax for {inr(inputs.basic + inputs.hra + inputs.bonus)} a year, {result['rules']['label']}**\n\n{_table(result)}\n\n{words}\n\n"
            f"**What I assumed**\n" + "\n".join(f"- {a}" for a in assumptions)
            + (f"\n\n**Tell me more to improve this:** {', '.join(missing[:4])}." if missing else "")
            + "\n\nFor the slab-by-slab breakdown, charts, a What-If simulator and a PDF, open **Income Tax Calculator** in the sidebar.")
    prefill = {k: v for k, v in inputs.__dict__.items() if v not in (0, 0.0, False)}
    return _finish(body, language, prefill)

"""A one-page-or-two PDF of a calculation. English only; amounts are written "Rs." because the standard PDF fonts have no rupee sign."""

from io import BytesIO
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from src.tax_calculator.models import TaxInputs
from src.tax_calculator.tax_explainer import CONSULT, ESTIMATE_NOTE, REGIME_NAMES, build_insights, render
from src.tax_calculator.tax_rules import inr

NAVY, BLUE, SAFFRON, IVORY = colors.HexColor("#17365D"), colors.HexColor("#244F78"), colors.HexColor("#E99A35"), colors.HexColor("#F7F5EF")
DEDUCTION_NAMES = {"80c": "Savings deduction (80C-type)", "80ccd1b": "Extra NPS deduction", "80ccd2": "Employer NPS", "80d_self": "Health insurance (self and family)",
                   "80d_parents": "Health insurance (parents)", "80e": "Education loan interest", "80g": "Donations", "other": "Other deductions (not validated)",
                   "80tta": "Savings interest deduction", "80ttb": "Senior citizen interest deduction"}


def money(amount: float) -> str:
    return inr(amount).replace("₹", "Rs. ")


def build_pdf(inputs: TaxInputs, result: dict[str, Any]) -> bytes:
    new, old, rules = result["new"], result["old"], result["rules"]
    base = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13, textColor=NAVY)
    small = ParagraphStyle("small", parent=body, fontSize=8, leading=10.5, textColor=colors.HexColor("#444444"))
    h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=18, leading=22, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=12, leading=15, spaceBefore=10, spaceAfter=4, textColor=BLUE)

    def p(text: str, style=body) -> Paragraph:
        return Paragraph(escape(text), style)

    rows = [["", REGIME_NAMES["new"], REGIME_NAMES["old"]]]
    for label, key in (("Gross annual income", "gross_income"), ("Taxable income", "taxable_income"), ("Tax on income", "tax_on_income"), ("Tax on share gains", "tax_on_gains"),
                       ("Rebate", "rebate"), ("Marginal relief (rebate)", "marginal_relief_rebate"), ("Surcharge", "surcharge"),
                       ("Marginal relief (surcharge)", "marginal_relief_surcharge"), ("Health and education cess", "cess"), ("Estimated total tax", "total_tax"),
                       ("TDS already paid", "tds"), ("Advance tax paid", "advance_tax")):
        rows.append([label, money(new[key]), money(old[key])])
    rows.append(["Tax still to pay (negative = excess paid)", money(new["balance"]), money(old["balance"])])
    rows.append(["Effective tax rate", f"{new['effective_rate']}%", f"{old['effective_rate']}%"])
    table = Table(rows, colWidths=[80 * mm, 45 * mm, 45 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"), ("FONTSIZE", (0, 0), (-1, -1), 9), ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, IVORY]), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#CCCCCC")),
        ("FONTNAME", (0, 10), (-1, 10), "Helvetica-Bold"), ("TEXTCOLOR", (0, 10), (-1, 10), NAVY), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    story: list = [p("TaxSaathi - Income Tax Estimate", h1), p(f"{rules['label']} - {rules['act']}", body), Spacer(1, 6), p(ESTIMATE_NOTE, small),
                   p("Rule check: " + {"official": "read on the Income Tax Department page", "secondary": "checked against published tax guides only",
                                       "provisional": "provisional - not read in the Act itself"}[rules["verification"]] + f" (checked {rules['verified_on']}).", small),
                   p("Regime comparison", h2), table, p("What this means", h2)]
    story += [p("- " + render(i)) for i in build_insights(inputs, result)]
    allowed = [d for d in old["deductions"] if d["allowed"]]
    if allowed:
        story += [p("Old-regime deductions counted", h2)] + [p(f"- {DEDUCTION_NAMES.get(d['key'], d['key'])}: {money(d['allowed'])} (entered {money(d['claimed'])})", body) for d in allowed]
    story += [p("Rule sources", h2)] + [p(f"- {s['url']} - {s['note']}", small) for s in rules["sources"]]
    story += [Spacer(1, 8), p(CONSULT, ParagraphStyle("c", parent=body, fontName="Helvetica-Bold")),
              p("TaxSaathi does not file returns or send anything to the Income Tax Department. Nothing you enter is stored.", small)]

    buffer = BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title="TaxSaathi tax estimate").build(story)
    return buffer.getvalue()

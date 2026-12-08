"""Phase 1: Load, clean, and extract structured income-tax announcements from the 5 Union Budget PDFs."""

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
from pypdf import PdfReader

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
PROCESSED_DIR = DATA_DIR / "processed"

BUDGET_PDFS: list[tuple[str, str]] = [
    ("2021-22", "bs202122.pdf"),
    ("2022-23", "bs202223.pdf"),
    ("2023-24", "bs2023_24.pdf"),
    ("2024-25", "bs2024_25.pdf"),
    ("2025-26", "bs2025_26.pdf"),
]

TAX_KEYWORDS = [
    "income tax",
    "income-tax",
    "personal income",
    "tax regime",
    "new regime",
    "old regime",
    "slab",
    "rebate",
    "standard deduction",
    "tds",
    "tcs",
    "tax deducted at source",
    "tax collected at source",
    "updated return",
    "return of income",
    "itr",
    "senior citizen",
    "family pension",
    "nps",
    "capital gains",
    "surcharge",
    "leave encashment",
    "virtual digital asset",
    "angel tax",
    "direct tax",
    "assessment",
    "reassessment",
    "vivad se vishwas",
    "self-occupied",
]


def clean_text(raw: str) -> str:
    """Clean PDF extraction artifacts without altering numbers or meaning."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    # Rejoin hyphenated words broken across lines
    text = re.sub(r"(\w+)-\n(\w+)", r"\1\2", text)
    # Normalize backtick rupee artifact (` 12 lakh -> ₹12 lakh)
    text = re.sub(r"`\s*(\d)", r"₹\1", text)
    # Collapse multiple spaces
    text = re.sub(r"[ \t]+", " ", text)
    # Collapse excessive newlines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def classify_tax_category(text: str) -> str:
    """Assign a primary tax_category based on paragraph content."""
    lower = text.lower()
    if "slab" in lower or "tax rate structure" in lower:
        return "slabs"
    if "rebate" in lower or "no income tax" in lower or "no tax" in lower:
        return "rebate"
    if "standard deduction" in lower or "family pension" in lower or "leave encashment" in lower:
        return "standard_deduction"
    if "tds" in lower or "tcs" in lower or "tax deducted at source" in lower or "tax collected at source" in lower:
        return "tds_tcs"
    if "capital gain" in lower:
        return "capital_gains"
    if "surcharge" in lower:
        return "surcharge"
    if "updated return" in lower or "reassessment" in lower or "vivad se vishwas" in lower or "filing" in lower:
        return "filing_compliance"
    if "new regime" in lower or "old regime" in lower or "default regime" in lower:
        return "regime_comparison"
    return "direct_tax_general"


def detect_regime(text: str) -> str:
    """Detect whether the announcement applies to New Regime, Old Regime, Both, or General."""
    lower = text.lower()
    has_new = "new regime" in lower or "new tax regime" in lower or "new personal" in lower
    has_old = "old regime" in lower or "old tax regime" in lower
    if has_new and has_old:
        return "Both (Old & New)"
    if has_new:
        return "New Tax Regime"
    if has_old:
        return "Old Tax Regime"
    return "General / Applicable"


def extract_values_and_limits(text: str) -> str:
    """Extract rupee amounts, percentages, and year limits mentioned in the text."""
    matches = re.findall(
        r"(?:₹\s*[\d,]+(?:\.\d+)?(?:\s*(?:lakh|crore|lakhs|crores))?|\d+(?:\.\d+)?\s*(?:per cent|%))",
        text,
        flags=re.IGNORECASE,
    )
    # Deduplicate while preserving order
    seen: set[str] = set()
    unique = []
    for m in matches:
        norm = " ".join(m.split())
        if norm not in seen:
            seen.add(norm)
            unique.append(norm)
    return "; ".join(unique[:8]) if unique else "N/A"


def extract_paragraphs_from_pdf(budget_year: str, filename: str) -> list[dict[str, Any]]:
    """Extract cleaned, paragraph-numbered entries from a single budget PDF."""
    pdf_path = DATA_DIR / filename
    if not pdf_path.exists():
        raise FileNotFoundError(f"Required budget PDF missing: {pdf_path}")

    reader = PdfReader(str(pdf_path))
    paragraphs: list[dict[str, Any]] = []
    current_para: dict[str, Any] | None = None

    para_start_re = re.compile(r"^\s*(\d{1,3})\.\s+(.*)$")

    for page_idx, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        cleaned = clean_text(raw_text)
        if not cleaned:
            continue

        for line in cleaned.split("\n"):
            line_stripped = line.strip()
            if not line_stripped or line_stripped.isdigit():
                continue

            match = para_start_re.match(line_stripped)
            if match:
                if current_para is not None:
                    paragraphs.append(current_para)
                para_num = match.group(1)
                para_text = match.group(2).strip()
                current_para = {
                    "budget_year": budget_year,
                    "source_filename": filename,
                    "pdf_page_number": page_idx,
                    "paragraph_number": para_num,
                    "text": para_text,
                }
            elif current_para is not None:
                current_para["text"] += " " + line_stripped

    if current_para is not None:
        paragraphs.append(current_para)

    return paragraphs


def is_relevant_tax_paragraph(text: str) -> bool:
    """Check if a paragraph is relevant to income-tax announcements."""
    lower = text.lower()
    return any(kw in lower for kw in TAX_KEYWORDS)


def run_phase1() -> None:
    """Run Phase 1 extraction, cleaning, and structured dataset creation."""
    all_paragraphs: list[dict[str, Any]] = []
    structured_rows: list[dict[str, Any]] = []

    for budget_year, filename in BUDGET_PDFS:
        paras = extract_paragraphs_from_pdf(budget_year, filename)
        all_paragraphs.extend(paras)

        for p in paras:
            if is_relevant_tax_paragraph(p["text"]):
                structured_rows.append(
                    {
                        "budget_year": p["budget_year"],
                        "tax_category": classify_tax_category(p["text"]),
                        "announcement": p["text"],
                        "values_and_limits": extract_values_and_limits(p["text"]),
                        "regime_applicability": detect_regime(p["text"]),
                        "paragraph_number": p["paragraph_number"],
                        "pdf_page_number": p["pdf_page_number"],
                        "source_filename": p["source_filename"],
                    }
                )

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    # Save extracted speeches JSON
    speeches_path = PROCESSED_DIR / "extracted_speeches.json"
    with open(speeches_path, "w", encoding="utf-8") as f:
        json.dump(all_paragraphs, f, indent=2, ensure_ascii=False)

    # Save structured CSV and Excel
    df = pd.DataFrame(structured_rows)
    csv_path = PROCESSED_DIR / "tax_announcements.csv"
    xlsx_path = PROCESSED_DIR / "tax_announcements.xlsx"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    df.to_excel(xlsx_path, index=False)

    print(f"Total paragraphs extracted: {len(all_paragraphs)}")
    print(f"Relevant income-tax announcements: {len(df)}")
    print("\nCounts by budget_year:")
    print(df["budget_year"].value_counts().sort_index().to_string())
    print("\nCounts by tax_category:")
    print(df["tax_category"].value_counts().to_string())


if __name__ == "__main__":
    run_phase1()

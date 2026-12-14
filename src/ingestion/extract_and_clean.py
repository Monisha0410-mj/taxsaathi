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
    if "rebate" in lower or "no income tax" in lower or "no tax payable" in lower:
        return "rebate"
    if "slab" in lower or "tax rate structure" in lower:
        return "slabs"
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


# Direct-tax pages of each speech: Part B "Direct Taxes" paragraphs, and the matching annexure.
# Everything outside these ranges (schemes, customs, GST) is not income tax.
DIRECT_TAX_PAGES: dict[str, dict[str, tuple[int, int] | None]] = {
    "2021-22": {"speech": (31, 36), "annexure": (48, 55)},
    "2022-23": {"speech": (25, 29), "annexure": None},
    "2023-24": {"speech": (34, 38), "annexure": (39, 49)},
    "2024-25": {"speech": (29, 34), "annexure": (54, 62)},
    "2025-26": {"speech": (27, 32), "annexure": (50, 60)},
}

SPEECH_ITEM_RE = re.compile(r"^(\d{3})\.\s*(.*)$")
LETTER_ITEM_RE = re.compile(r"^([A-Z]\.\d{1,2})\.?\s+(.*)$")
NUMBER_ITEM_RE = re.compile(r"^(\d{1,2})\.\s+(.*)$")
ROMAN_HEADING_RE = re.compile(r"^(\([ivx]+\))\s+[A-Z]")
# Quotations in Tamil / Devanagari scripts and their transliterations extract as garbage.
NON_ENGLISH_RE = re.compile(r"[\u0900-\u0DFF\u0100-\u024F\u1E00-\u1EFF´¯{}]")


def page_lines(reader: PdfReader, first: int, last: int):
    """Yield (page_number, line) for the meaningful lines in a page range."""
    for page_number in range(first, min(last, len(reader.pages)) + 1):
        for line in clean_text(reader.pages[page_number - 1].extract_text() or "").split("\n"):
            line = line.strip()
            if line and not line.isdigit() and not NON_ENGLISH_RE.search(line):
                yield page_number, line


def extract_paragraphs_from_pdf(budget_year: str, filename: str) -> list[dict[str, Any]]:
    """Extract the numbered direct-tax paragraphs and annexure items from one speech."""
    pdf_path = DATA_DIR / filename
    if not pdf_path.exists():
        raise FileNotFoundError(f"Required budget PDF missing: {pdf_path}")

    reader = PdfReader(str(pdf_path))
    paragraphs: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    def start(number: str, reference: str, page: int, text: str) -> None:
        nonlocal current
        if current is not None:
            paragraphs.append(current)
        current = {
            "budget_year": budget_year,
            "source_filename": filename,
            "pdf_page_number": page,
            "paragraph_number": number,
            "reference": reference,
            "text": text.strip(),
        }

    def finish() -> None:
        nonlocal current
        if current is not None:
            paragraphs.append(current)
        current = None

    ranges = DIRECT_TAX_PAGES[budget_year]

    started = False
    for page, line in page_lines(reader, *ranges["speech"]):
        if re.match(r"^(Direct Tax(es)?( Proposals)?|PART B)$", line, re.IGNORECASE):
            started = True
            continue
        if started and re.match(r"^Indirect Tax(es)?( Proposals)?$", line, re.IGNORECASE):
            break
        if not started:
            continue
        match = SPEECH_ITEM_RE.match(line)
        if match:
            start(match.group(1), f"Paragraph {match.group(1)}", page, match.group(2))
        elif line.startswith("*****") or line.startswith("Annex"):
            finish()
        elif current is not None:
            current["text"] += " " + line
    finish()

    if ranges["annexure"]:
        heading = ""
        for page, line in page_lines(reader, *ranges["annexure"]):
            if re.match(r"^(ANNEXURE TO THE BUDGET SPEECH|Amendments relating to Indirect)", line, re.IGNORECASE):
                break
            roman = ROMAN_HEADING_RE.match(line)
            if roman and budget_year == "2025-26":
                finish()
                heading = roman.group(1)
                continue
            match = LETTER_ITEM_RE.match(line) or NUMBER_ITEM_RE.match(line)
            if match:
                number = f"{heading}-{match.group(1)}" if heading else match.group(1)
                start(number, f"Annexure item {number}", page, match.group(2))
            elif current is not None:
                current["text"] += " " + line
        finish()

    # An item number can repeat under different annexure sub-headings; keep references unique.
    seen: dict[str, int] = {}
    for item in paragraphs:
        ref = item["reference"]
        seen[ref] = seen.get(ref, 0) + 1
        if seen[ref] > 1:
            item["reference"] = f"{ref} (p. {item['pdf_page_number']}, entry {seen[ref]})"

    return [p for p in paragraphs if len(p["text"].split()) >= 8]


def run_phase1() -> None:
    """Run Phase 1 extraction, cleaning, and structured dataset creation."""
    all_paragraphs: list[dict[str, Any]] = []
    structured_rows: list[dict[str, Any]] = []

    for budget_year, filename in BUDGET_PDFS:
        paras = extract_paragraphs_from_pdf(budget_year, filename)
        all_paragraphs.extend(paras)

        for p in paras:
            structured_rows.append(
                {
                    "budget_year": p["budget_year"],
                    "tax_category": classify_tax_category(p["text"]),
                    "announcement": p["text"],
                    "values_and_limits": extract_values_and_limits(p["text"]),
                    "regime_applicability": detect_regime(p["text"]),
                    "paragraph_number": p["paragraph_number"],
                    "reference": p["reference"],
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

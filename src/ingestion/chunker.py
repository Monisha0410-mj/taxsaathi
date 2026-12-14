"""Phase 2: Paragraph-aware chunking for TaxSaathi RAG."""

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[2]
PROCESSED_DIR = BASE_DIR / "data" / "processed"

MAX_WORDS = 250
OVERLAP_SENTENCES = 2

REQUIRED_METADATA_KEYS = {
    "chunk_id",
    "reference",
    "budget_year",
    "paragraph_number",
    "pdf_page_number",
    "source_filename",
    "tax_category",
    "eligibility_conditions",
}


def split_sentences(text: str) -> list[str]:
    """Split text into sentences at punctuation boundaries."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def chunk_oversized_text(
    text: str, header: str, max_words: int = MAX_WORDS, overlap: int = OVERLAP_SENTENCES
) -> list[str]:
    """Split oversized text at sentence boundaries with overlap and a context header."""
    sentences = split_sentences(text)
    if not sentences:
        return [f"{header}\n{text}"]

    chunks: list[str] = []
    idx = 0
    while idx < len(sentences):
        current: list[str] = []
        word_count = 0
        start_idx = idx

        while idx < len(sentences):
            sent_words = len(sentences[idx].split())
            if current and word_count + sent_words > max_words:
                break
            current.append(sentences[idx])
            word_count += sent_words
            idx += 1

        chunks.append(f"{header}\n" + " ".join(current))
        if idx >= len(sentences):
            break
        # Step back by overlap sentences for context continuity
        idx = max(start_idx + 1, idx - overlap)

    return chunks


def build_chunks(csv_path: Path) -> list[dict[str, Any]]:
    """Build paragraph-aware chunks with full metadata from tax_announcements.csv."""
    df = pd.read_csv(csv_path)
    chunks: list[dict[str, Any]] = []

    for row_idx, row in df.iterrows():
        budget_year = str(row["budget_year"])
        para_num = str(row["paragraph_number"])
        page_num = int(row["pdf_page_number"])
        source_file = str(row["source_filename"])
        tax_cat = str(row["tax_category"])
        regime = str(row["regime_applicability"])
        limits = str(row["values_and_limits"])
        text = str(row["announcement"]).strip()

        reference = str(row["reference"])
        eligibility = f"Regime: {regime} | Key values/limits: {limits}"
        header = f"[Budget {budget_year} | {tax_cat} | {reference}]"

        words = text.split()
        if len(words) <= 300:
            sub_texts = [text]
        else:
            sub_texts = chunk_oversized_text(text, header)

        for sub_idx, sub_text in enumerate(sub_texts, start=1):
            chunk_id = f"{budget_year}_p{para_num}_{row_idx}_{sub_idx}"
            chunks.append(
                {
                    "text": sub_text,
                    "metadata": {
                        "chunk_id": chunk_id,
                        "budget_year": budget_year,
                        "paragraph_number": para_num,
                        "reference": reference,
                        "pdf_page_number": page_num,
                        "source_filename": source_file,
                        "tax_category": tax_cat,
                        "eligibility_conditions": eligibility,
                    },
                }
            )

    return chunks


def validate_chunks(chunks: list[dict[str, Any]]) -> None:
    """Ensure every chunk has non-empty text and all required metadata keys."""
    if not chunks:
        raise ValueError("No chunks were generated.")
    for i, ch in enumerate(chunks):
        if not ch.get("text", "").strip():
            raise ValueError(f"Chunk {i} has empty text.")
        meta = ch.get("metadata", {})
        missing = REQUIRED_METADATA_KEYS - set(meta.keys())
        if missing:
            raise ValueError(f"Chunk {i} missing metadata keys: {missing}")


def run_phase2() -> None:
    csv_path = PROCESSED_DIR / "tax_announcements.csv"
    out_path = PROCESSED_DIR / "processed_chunks.json"

    chunks = build_chunks(csv_path)
    validate_chunks(chunks)

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(chunks, f, indent=2, ensure_ascii=False)

    print(f"Total chunks generated & validated: {len(chunks)}")
    print(f"Saved to: {out_path}")


if __name__ == "__main__":
    run_phase2()

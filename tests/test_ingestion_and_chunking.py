"""Phase 8 Tests: Ingestion, Chunking, Metadata, and ChromaDB verification."""

import json
from pathlib import Path

import chromadb
import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
CSV_PATH = BASE_DIR / "data" / "processed" / "tax_announcements.csv"
CHUNKS_PATH = BASE_DIR / "data" / "processed" / "processed_chunks.json"
CHROMA_DIR = BASE_DIR / "data" / "Chroma"

EXPECTED_YEARS = {"2021-22", "2022-23", "2023-24", "2024-25", "2025-26"}
REQUIRED_META_KEYS = {
    "chunk_id",
    "reference",
    "budget_year",
    "paragraph_number",
    "pdf_page_number",
    "source_filename",
    "tax_category",
    "eligibility_conditions",
}


def test_structured_csv_covers_all_five_years():
    df = pd.read_csv(CSV_PATH)
    assert len(df) == 321
    assert set(df["budget_year"].unique()) == EXPECTED_YEARS
    for col in ["budget_year", "tax_category", "announcement", "paragraph_number", "pdf_page_number", "source_filename"]:
        assert col in df.columns
        assert df[col].notna().all()


def test_processed_chunks_schema_and_count():
    with open(CHUNKS_PATH, "r", encoding="utf-8") as f:
        chunks = json.load(f)
    assert len(chunks) == 322
    for ch in chunks:
        assert ch.get("text", "").strip() != ""
        meta = ch.get("metadata", {})
        assert REQUIRED_META_KEYS.issubset(set(meta.keys()))
        assert meta["budget_year"] in EXPECTED_YEARS
        assert int(meta["pdf_page_number"]) >= 1


def test_chromadb_reopens_with_matching_count():
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    col = client.get_collection(name="taxsaathi_budgets")
    assert col.count() == 322

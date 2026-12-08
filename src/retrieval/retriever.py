"""Phase 4: Hybrid retrieval using ChromaDB (data/Chroma/) and structured CSV (data/processed/tax_announcements.csv)."""

import re
from pathlib import Path
from typing import Any

import chromadb
import pandas as pd
from fastembed import TextEmbedding

BASE_DIR = Path(__file__).resolve().parents[2]
CHROMA_DIR = BASE_DIR / "data" / "Chroma"
CSV_PATH = BASE_DIR / "data" / "processed" / "tax_announcements.csv"
COLLECTION_NAME = "taxsaathi_budgets"
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"

VALID_YEARS = {"2021-22", "2022-23", "2023-24", "2024-25", "2025-26"}
SIMILARITY_THRESHOLD = 0.45


class TaxSaathiRetriever:
    """Lightweight CPU-only hybrid retriever (ChromaDB + structured CSV)."""

    def __init__(self) -> None:
        self.client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        self.collection = self.client.get_collection(name=COLLECTION_NAME)
        self.embedder = TextEmbedding(model_name=EMBEDDING_MODEL)
        self.df = pd.read_csv(CSV_PATH)

    @staticmethod
    def extract_budget_years(query: str) -> list[str]:
        """Extract normalized budget years (e.g., '2025-26') from query."""
        matches = re.findall(r"(20\d{2})\s*[-–]\s*(\d{2,4})", query)
        years = []
        for start, end in matches:
            end_short = end[-2:]
            years.append(f"{start}-{end_short}")
        return years

    @staticmethod
    def detect_tax_category(query: str) -> str | None:
        """Map query keywords to a tax_category metadata value."""
        q = query.lower()
        if "slab" in q or "tax rate" in q:
            return "slabs"
        if "rebate" in q or "no-tax" in q or "no tax" in q:
            return "rebate"
        if "standard deduction" in q or "family pension" in q or "leave encashment" in q:
            return "standard_deduction"
        if "tds" in q or "tcs" in q:
            return "tds_tcs"
        if "capital gain" in q:
            return "capital_gains"
        if "surcharge" in q:
            return "surcharge"
        if "updated return" in q or "reassessment" in q or "filing" in q:
            return "filing_compliance"
        if "old" in q and "new" in q and "regime" in q:
            return "regime_comparison"
        return None

    @staticmethod
    def is_comparison_query(query: str, years: list[str]) -> bool:
        q = query.lower()
        keywords = ["compare", "comparison", "over five years", "5 years", "evolution", "changed over", "history"]
        return len(years) > 1 or any(kw in q for kw in keywords)

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        session_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run hybrid retrieval and return vector results, structured rows, and status."""
        years = self.extract_budget_years(query)
        out_of_scope_years = [y for y in years if y not in VALID_YEARS]
        if out_of_scope_years and not any(y in VALID_YEARS for y in years):
            return {
                "status": "insufficient",
                "reason": f"Requested year(s) {out_of_scope_years} are outside the 2021-22 to 2025-26 dataset.",
                "vector_results": [],
                "structured_rows": [],
            }

        tax_category = self.detect_tax_category(query)
        is_comparison = self.is_comparison_query(query, years)

        # Follow-up resolution using session_context
        if session_context and not years and not is_comparison:
            if any(w in query.lower() for w in ["previous", "earlier", "before", "that", "it"]):
                if not tax_category:
                    tax_category = session_context.get("last_tax_category")

        where_filter: dict[str, Any] | None = None
        valid_years = [y for y in years if y in VALID_YEARS]
        if len(valid_years) == 1 and tax_category:
            where_filter = {"$and": [{"budget_year": valid_years[0]}, {"tax_category": tax_category}]}
        elif len(valid_years) == 1:
            where_filter = {"budget_year": valid_years[0]}
        elif tax_category and not is_comparison:
            where_filter = {"tax_category": tax_category}

        q_vec = next(self.embedder.embed([query])).tolist()
        raw = self.collection.query(
            query_embeddings=[q_vec],
            n_results=top_k,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        vector_results = []
        for i in range(len(raw["ids"][0])):
            dist = raw["distances"][0][i]
            score = round(1.0 - dist, 4)
            if score >= SIMILARITY_THRESHOLD:
                vector_results.append(
                    {
                        "score": score,
                        "text": raw["documents"][0][i],
                        "metadata": raw["metadatas"][0][i],
                    }
                )

        structured_rows = []
        if is_comparison or tax_category:
            sub_df = self.df
            if valid_years:
                sub_df = sub_df[sub_df["budget_year"].isin(valid_years)]
            if tax_category:
                sub_df = sub_df[sub_df["tax_category"] == tax_category]
            structured_rows = sub_df[
                ["budget_year", "tax_category", "values_and_limits", "paragraph_number", "pdf_page_number", "source_filename"]
            ].to_dict(orient="records")

        if not vector_results and not structured_rows:
            return {
                "status": "insufficient",
                "reason": "No relevant passages found above the similarity threshold.",
                "vector_results": [],
                "structured_rows": [],
            }

        return {
            "status": "ok",
            "is_comparison": is_comparison,
            "filters_applied": where_filter,
            "vector_results": vector_results,
            "structured_rows": structured_rows[:10],
        }


if __name__ == "__main__":
    retriever = TaxSaathiRetriever()
    test_queries = [
        "What changed in income tax in Budget 2025-26?",
        "How has the no-tax income limit changed over five years?",
        "What were the income tax slabs in Budget 2018-19?",
    ]

    for q in test_queries:
        print("=" * 80)
        print(f"QUERY: {q}")
        res = retriever.retrieve(q, top_k=5)
        print(f"STATUS: {res['status']}")
        if res["status"] == "insufficient":
            print(f"REASON: {res['reason']}")
            continue

        print(f"FILTERS: {res['filters_applied']} | STRUCTURED ROWS: {len(res['structured_rows'])}")
        for idx, item in enumerate(res["vector_results"], start=1):
            m = item["metadata"]
            snippet = item["text"][:150].replace("\n", " ")
            print(
                f"  {idx}. [Score: {item['score']}] Budget {m['budget_year']}, "
                f"Para {m['paragraph_number']}, Page {m['pdf_page_number']} "
                f"({m['source_filename']} | {m['tax_category']})\n"
                f"     \"{snippet}...\""
            )

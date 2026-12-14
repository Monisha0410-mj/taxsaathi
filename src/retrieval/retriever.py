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
        self.df = pd.read_csv(CSV_PATH, dtype={"paragraph_number": str})

    @staticmethod
    def extract_budget_years(query: str) -> list[str]:
        """Extract normalized budget years (e.g., '2025-26') from query."""
        years = [f"{start}-{end[-2:]}" for start, end in re.findall(r"(20\d{2})\s*[-–‑/]\s*(\d{4}|\d{2})", query)]
        if not years:
            # "Budget 2025", "in 2023" -> the budget presented in that year.
            for start in re.findall(r"\b(?:budget|in|fy|year)\s+(20\d{2})\b", query, flags=re.IGNORECASE):
                years.append(f"{start}-{(int(start) + 1) % 100:02d}")
        return list(dict.fromkeys(years))

    @staticmethod
    def detect_tax_category(query: str) -> str | None:
        """Map query keywords to a tax_category metadata value."""
        q = query.lower()
        if "slab" in q or "tax rate" in q:
            return "slabs"
        if any(k in q for k in ["rebate", "no-tax", "no tax", "exemption limit", "tax free", "tax-free"]):
            return "rebate"
        if "standard deduction" in q or "family pension" in q or "leave encashment" in q:
            return "standard_deduction"
        if re.search(r"\b(tds|tcs)\b", q):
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
    def priority_categories(query: str, tax_category: str | None) -> list[str]:
        """Small categories whose every passage should be considered for this question."""
        q = query.lower()
        personal = ["rebate", "slabs", "standard_deduction"]
        if tax_category == "rebate":
            return ["rebate"]
        if tax_category == "slabs":
            return ["rebate", "slabs"]
        if tax_category == "standard_deduction":
            return ["standard_deduction"]
        if tax_category == "regime_comparison":
            return ["regime_comparison", *personal]
        if tax_category == "surcharge":
            return ["surcharge"]
        if tax_category is None and any(k in q for k in ["salaried", "salary", "regime", "income tax", "income-tax", "deduction", "what changed", "major"]):
            return personal
        return []

    @staticmethod
    def expand_query(query: str) -> str:
        """Add the words the speeches themselves use."""
        q = query.lower()
        extra = []
        if any(k in q for k in ["no-tax", "no tax", "exemption limit", "tax free", "tax-free", "rebate"]):
            extra.append("rebate, no income tax payable, new tax regime exemption limit")
        if "salaried" in q or "salary" in q:
            extra.append("salaried employees standard deduction personal income tax new regime")
        if "slab" in q or "regime" in q:
            extra.append("new tax regime rate structure slabs old regime default")
        return " ".join([query, *extra])

    @staticmethod
    def is_comparison_query(query: str, years: list[str]) -> bool:
        q = query.lower()
        keywords = ["compare", "comparison", "difference", "over five years", "five years", "5 years", "over the years",
                    "evolution", "changed over", "history", "previous", "earlier"]
        return len(years) > 1 or any(kw in q for kw in keywords)

    def _search(self, vector: list[float], n: int, where: dict[str, Any] | None) -> list[dict[str, Any]]:
        raw = self.collection.query(
            query_embeddings=[vector],
            n_results=n,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        results = []
        for text, meta, dist in zip(raw["documents"][0], raw["metadatas"][0], raw["distances"][0]):
            score = round(1.0 - dist, 4)
            if score >= SIMILARITY_THRESHOLD:
                results.append({"score": score, "text": text, "metadata": meta})
        return results

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        session_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run hybrid retrieval and return vector results, structured rows, and status."""
        years = self.extract_budget_years(query)
        valid_years = [y for y in years if y in VALID_YEARS]
        if years and not valid_years:
            return {
                "status": "insufficient",
                "reason": f"{', '.join(years)} is outside the 2021-22 to 2025-26 speeches.",
                "vector_results": [],
                "structured_rows": [],
            }

        search_text = query
        tax_category = self.detect_tax_category(query)
        context = session_context or {}
        if not years and re.search(r"\b(previous|earlier|before|that|this|it|those)\b", query.lower()):
            if context.get("last_query"):
                search_text = f"{context['last_query']} {query}"
                tax_category = tax_category or self.detect_tax_category(context["last_query"])
            tax_category = tax_category or context.get("last_tax_category")

        is_comparison = self.is_comparison_query(query, valid_years)
        vector = next(self.embedder.embed([self.expand_query(search_text)])).tolist()

        # One year: search deeply in it. Otherwise give every year its own share of results.
        target_years = valid_years or sorted(VALID_YEARS)
        per_year = max(top_k, 8) if len(target_years) == 1 else (4 if len(target_years) == 2 else 2)

        priority = self.priority_categories(search_text, tax_category)
        results: list[dict[str, Any]] = []
        for year in target_years:
            year_filter = {"budget_year": year}
            found: list[dict[str, Any]] = []
            if priority:
                found += self._search(
                    vector,
                    min(per_year, 5),
                    {"$and": [year_filter, {"tax_category": {"$in": priority}}]},
                )
            elif tax_category:
                found += self._search(vector, per_year, {"$and": [year_filter, {"tax_category": tax_category}]})
            # A "Nil" slab is not the no-tax limit: leave slab tables out of those questions.
            fill_filter = (
                {"$and": [year_filter, {"tax_category": {"$ne": "slabs"}}]} if tax_category == "rebate" else year_filter
            )
            for item in self._search(vector, per_year, fill_filter):
                if len(found) >= per_year:
                    break
                if all(item["metadata"]["chunk_id"] != f["metadata"]["chunk_id"] for f in found):
                    found.append(item)
            results += found[:per_year]

        structured_rows: list[dict[str, Any]] = []
        categories = priority or ([tax_category] if tax_category else [])
        if categories:
            rows = self.df[self.df["tax_category"].isin(categories) & self.df["budget_year"].isin(target_years)]
            structured_rows = rows[
                ["budget_year", "tax_category", "values_and_limits", "reference", "pdf_page_number", "source_filename"]
            ].fillna("").to_dict(orient="records")

        if not results:
            return {
                "status": "insufficient",
                "reason": "No relevant passages found above the similarity threshold.",
                "vector_results": [],
                "structured_rows": [],
            }

        return {
            "status": "ok",
            "is_comparison": is_comparison,
            "filters_applied": {"budget_year": target_years, "priority_categories": priority},
            "vector_results": results,
            "structured_rows": structured_rows[:12],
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
                f"{m['reference']}, Page {m['pdf_page_number']} "
                f"({m['source_filename']} | {m['tax_category']})\n"
                f"     \"{snippet}...\""
            )

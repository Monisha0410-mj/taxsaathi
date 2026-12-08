"""Phase 5: Grounded plain-language answer generation using Groq free-tier API."""

import os
from typing import Any

from groq import Groq

from src.retrieval.config import get_groq_api_key
from src.retrieval.retriever import TaxSaathiRetriever

GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
TEMPERATURE = 0.2
MAX_TOKENS = 500

PROPOSAL_NOTICE = (
    "Budget speech announcements are proposals or statements made at the time of the "
    "speech and may differ from the final law. Refer to the applicable enacted law for "
    "the final legal position."
)
CONSULT_DISCLAIMER = "Consult a tax professional for your situation."

SYSTEM_PROMPT = """You are TaxSaathi, an educational AI assistant that explains Indian Union Budget income-tax announcements (2021-22 to 2025-26) in plain, beginner-friendly language.

STRICT RULES:
1. Answer ONLY using the provided Retrieved Passages and Structured Comparison Rows.
2. Never invent tax rates, thresholds, paragraph numbers, page numbers, or filenames.
3. Cite every factual statement using the exact format: Budget YYYY-YY, Paragraph X, Page Y (source_filename).
4. For multi-year comparisons, present a clear year-by-year summary or table preserving regime context.
5. If the provided context is insufficient, state clearly that the available budget speeches do not contain enough information.
6. Do NOT calculate personal tax liability or give personalized tax/investment advice."""


def format_context(retrieval_result: dict[str, Any]) -> str:
    """Format Phase 4 retrieval results into a compact prompt context."""
    parts: list[str] = []

    vector_results = retrieval_result.get("vector_results", [])
    if vector_results:
        parts.append("=== RETRIEVED BUDGET SPEECH PASSAGES ===")
        for idx, item in enumerate(vector_results, start=1):
            m = item["metadata"]
            parts.append(
                f"[{idx}] Budget {m['budget_year']} | Paragraph {m['paragraph_number']} | "
                f"Page {m['pdf_page_number']} | File: {m['source_filename']} | Category: {m['tax_category']}\n"
                f"{item['text']}"
            )

    structured_rows = retrieval_result.get("structured_rows", [])
    if structured_rows:
        parts.append("\n=== STRUCTURED COMPARISON ROWS ===")
        for row in structured_rows:
            parts.append(
                f"- Budget {row['budget_year']} ({row['tax_category']}): {row['values_and_limits']} "
                f"[Paragraph {row['paragraph_number']}, Page {row['pdf_page_number']}, {row['source_filename']}]"
            )

    return "\n\n".join(parts)


def generate_answer(
    query: str,
    retriever: TaxSaathiRetriever | None = None,
    session_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Retrieve grounded context and generate a plain-language answer via Groq."""
    if retriever is None:
        retriever = TaxSaathiRetriever()

    retrieval = retriever.retrieve(query, top_k=5, session_context=session_context)

    if retrieval["status"] == "insufficient":
        return {
            "answer": (
                f"The available Union Budget speeches (2021–22 to 2025–26) do not contain "
                f"sufficient information to answer this question.\n\n"
                f"Reason: {retrieval.get('reason', 'No relevant matches found.')}\n\n"
                f"{PROPOSAL_NOTICE}\n{CONSULT_DISCLAIMER}"
            ),
            "sources": [],
            "status": "insufficient",
        }

    api_key = get_groq_api_key()
    if not api_key:
        return {
            "answer": (
                "Groq API key is not configured. Please add your GROQ_API_KEY to the .env file.\n\n"
                f"{PROPOSAL_NOTICE}\n{CONSULT_DISCLAIMER}"
            ),
            "sources": [item["metadata"] for item in retrieval["vector_results"]],
            "status": "config_error",
        }

    context_str = format_context(retrieval)
    user_message = f"Question: {query}\n\nContext:\n{context_str}"

    try:
        client = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
        )
        raw_answer = response.choices[0].message.content.strip()
    except Exception as exc:
        return {
            "answer": (
                f"Unable to generate answer due to Groq API error: {type(exc).__name__}.\n\n"
                f"{PROPOSAL_NOTICE}\n{CONSULT_DISCLAIMER}"
            ),
            "sources": [item["metadata"] for item in retrieval["vector_results"]],
            "status": "api_error",
        }

    final_answer = f"{raw_answer}\n\n---\n*{PROPOSAL_NOTICE}*\n\n**{CONSULT_DISCLAIMER}**"
    return {
        "answer": final_answer,
        "sources": [item["metadata"] for item in retrieval["vector_results"]],
        "status": "ok",
    }


if __name__ == "__main__":
    r = TaxSaathiRetriever()
    test_questions = [
        "What changed in income tax in Budget 2025-26?",
        "How has the no-tax income limit changed over five years?",
    ]
    for q in test_questions:
        print("=" * 80)
        print(f"QUESTION: {q}")
        res = generate_answer(q, retriever=r)
        print(f"STATUS: {res['status']}")
        print(res["answer"])

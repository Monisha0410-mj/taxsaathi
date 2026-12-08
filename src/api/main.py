"""Phase 7.3: FastAPI backend serving the Google Stitch UI and TaxSaathi RAG pipeline."""

from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src.ingestion.extract_and_clean import BUDGET_PDFS
from src.retrieval.guardrails import run_guarded_pipeline
from src.retrieval.retriever import TaxSaathiRetriever

BASE_DIR = Path(__file__).resolve().parents[2]
UI_INDEX = BASE_DIR / "UI" / "index.html"
DATA_DIR = BASE_DIR / "data"
CSV_PATH = DATA_DIR / "processed" / "tax_announcements.csv"

ALLOWED_PDFS = {filename for _, filename in BUDGET_PDFS}

app = FastAPI(title="TaxSaathi API", version="1.0.0")

# Singleton instances loaded once at startup
retriever = TaxSaathiRetriever()
announcements_df = pd.read_csv(CSV_PATH).fillna("")


class ChatRequest(BaseModel):
    query: str
    session_context: dict[str, Any] | None = None


@app.get("/")
def serve_ui() -> FileResponse:
    """Serve the Google Stitch frontend entry point."""
    if not UI_INDEX.exists():
        raise HTTPException(status_code=404, detail="UI/index.html not found.")
    return FileResponse(UI_INDEX)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Health check endpoint for Render."""
    return {"status": "ok"}


@app.post("/api/chat")
def chat_endpoint(payload: ChatRequest) -> dict[str, Any]:
    """Run input guardrails -> Phase 4 retrieval -> Phase 5 Groq -> output guardrails."""
    return run_guarded_pipeline(
        query=payload.query,
        retriever=retriever,
        session_context=payload.session_context,
    )


@app.get("/api/announcements")
def get_announcements(
    budget_year: str | None = Query(default=None),
    tax_category: str | None = Query(default=None),
) -> dict[str, Any]:
    """Return structured announcements filtered by optional budget_year and tax_category."""
    df = announcements_df
    if budget_year:
        df = df[df["budget_year"] == budget_year]
    if tax_category:
        df = df[df["tax_category"] == tax_category]
    return {
        "count": len(df),
        "announcements": df.to_dict(orient="records"),
    }


@app.get("/api/pdfs/{filename}")
def get_pdf(filename: str) -> FileResponse:
    """Serve an allowlisted Union Budget PDF from data/."""
    if filename not in ALLOWED_PDFS:
        raise HTTPException(status_code=404, detail="PDF not found in allowlisted budget speeches.")
    pdf_path = DATA_DIR / filename
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF file missing on disk.")
    return FileResponse(pdf_path, media_type="application/pdf", filename=filename)

"""Phase 7.3: FastAPI backend serving the Google Stitch UI and TaxSaathi RAG pipeline."""

from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.api import history, speech, tax
from src.api.storage import is_postgres
from src.api.auth import block_cross_site_requests, require_user, router as auth_router
from src.ingestion.extract_and_clean import BUDGET_PDFS
from src.retrieval.guardrails import run_guarded_pipeline
from src.retrieval.retriever import TaxSaathiRetriever

BASE_DIR = Path(__file__).resolve().parents[2]
UI_INDEX = BASE_DIR / "UI" / "index.html"
DATA_DIR = BASE_DIR / "data"
CSV_PATH = DATA_DIR / "processed" / "tax_announcements.csv"

ALLOWED_PDFS = {filename for _, filename in BUDGET_PDFS}

app = FastAPI(title="TaxSaathi API", version="1.0.0")
app.include_router(auth_router)
app.include_router(history.router)
app.include_router(speech.router)
app.include_router(tax.router)
app.middleware("http")(block_cross_site_requests)
SIGNED_IN = [Depends(require_user)]
app.mount("/static", StaticFiles(directory=BASE_DIR / "UI"), name="static")

# Singleton instances loaded once at startup
retriever = TaxSaathiRetriever()
announcements_df = pd.read_csv(CSV_PATH, dtype={"paragraph_number": str}).fillna("")


class ChatRequest(BaseModel):
    query: str = Field(max_length=1000)
    session_context: dict[str, Any] | None = None
    conversation_id: str | None = Field(default=None, max_length=64)
    language: str = Field(default="en", max_length=8)  # en, kn-IN, hi-IN, te-IN, ta-IN or ml-IN


@app.get("/")
def serve_ui() -> FileResponse:
    """Serve the Google Stitch frontend entry point."""
    if not UI_INDEX.exists():
        raise HTTPException(status_code=404, detail="UI/index.html not found.")
    return FileResponse(UI_INDEX)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Health check endpoint for Render. "storage" says whether accounts survive a restart."""
    return {"status": "ok", "storage": "permanent" if is_postgres() else "temporary"}


@app.post("/api/chat")
def chat_endpoint(payload: ChatRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    """Run input guardrails -> Phase 4 retrieval -> Phase 5 Groq -> output guardrails."""
    result = run_guarded_pipeline(
        query=payload.query,
        retriever=retriever,
        session_context=payload.session_context,
        language=payload.language,
    )
    # Salary and deduction figures are not stored: a calculation is never written to the history.
    conversation_id = None if result.get("private") else history.save(user["id"], payload.conversation_id, payload.query, result)
    if conversation_id:
        result["conversation_id"] = conversation_id
    return result


@app.get("/api/announcements", dependencies=SIGNED_IN)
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


@app.get("/api/pdfs/{filename}", dependencies=SIGNED_IN)
def get_pdf(filename: str) -> FileResponse:
    """Serve an allowlisted Union Budget PDF from data/."""
    if filename not in ALLOWED_PDFS:
        raise HTTPException(status_code=404, detail="PDF not found in allowlisted budget speeches.")
    pdf_path = DATA_DIR / filename
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF file missing on disk.")
    return FileResponse(pdf_path, media_type="application/pdf", filename=filename, content_disposition_type="inline")

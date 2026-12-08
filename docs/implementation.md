# Implementation Roadmap: TaxSaathi

**Primary Sources of Truth:**
- [architecture.md](file:///c:/Users/HP/TaxxSaathi/docs/architecture.md)
- [problemstatement.txt](file:///c:/Users/HP/TaxxSaathi/docs/problemstatement.txt)

This document provides a phase-by-phase, beginner-friendly implementation roadmap for **TaxSaathi**, designed to run on **100% free and open-source tools** without requiring a GPU, paid APIs, or paid hosting.

> **Local vs. Deployed Execution:**
> - **Local Machine (Offline Ingestion – Phases 1–3):** PDF extraction, cleaning, chunking, structured CSV/Excel creation, embedding generation, and FAISS/ChromaDB index building run **once locally**.
> - **Deployed Render Instance (Online Retrieval – Phases 4–7):** Loads the prebuilt vector index and structured CSV/Excel file at startup, handles user queries, runs retrieval + guardrails, calls the Groq free-tier API, and serves the Streamlit UI.

---

## Phase 0 – Project Setup

### Task
Initialize the repository structure, Python virtual environment, dependencies, environment variables (`.env`), and Git configuration.

### Goal
Establish a clean, reproducible, zero-cost local development environment ready for offline data processing and online application development.

### Implementation Steps
1. **Create the project directory structure:**
   ```text
   TaxxSaathi/
   ├── data/                  # 5 original Union Budget PDFs (already present)
   ├── data_processed/        # Extracted text, chunks JSON, structured CSV/Excel, vector index
   ├── src/
   │   ├── ingestion/         # Phase 1–3 scripts (extract, clean, chunk, embed)
   │   ├── retrieval/         # Phase 4–6 modules (search, structured lookup, Groq, guardrails)
   │   └── ui/                # Phase 7 Streamlit app
   ├── tests/                 # Phase 8 unit & integration tests
   ├── docs/                  # Project documentation
   ├── .env                   # Local secrets (GROQ_API_KEY) - never committed
   ├── .env.example           # Template for required environment variables
   ├── .gitignore
   └── requirements.txt
   ```
2. **Create and activate a Python virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. **Create `requirements.txt`** with lightweight, free, open-source packages:
   ```text
   pypdf>=4.0.0
   pdfplumber>=0.11.0
   pandas>=2.2.0
   openpyxl>=3.1.2
   sentence-transformers>=3.0.0
   faiss-cpu>=1.8.0
   groq>=0.9.0
   streamlit>=1.35.0
   python-dotenv>=1.0.1
   pytest>=8.2.0
   ```
   Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
4. **Configure `.env` and `.env.example`:**
   - Sign up for a free Groq API key at `https://console.groq.com`.
   - Add `GROQ_API_KEY=your_key_here` to `.env` and `GROQ_API_KEY=` to `.env.example`.
5. **Configure `.gitignore`:**
   - Exclude `.venv/`, `.env`, `__pycache__/`, `.pytest_cache/`, and temporary scratch files.
   - **Important:** Do **not** ignore `data_processed/` if you plan to deploy precomputed embeddings and FAISS index to Render (free-tier Render has no persistent disk).

### Expected Files / Folders
- `requirements.txt`, `.env`, `.env.example`, `.gitignore`, `src/`, `data_processed/`, `tests/`

### Dependencies
- Python 3.10+ installed locally; Git installed.

### Exit Criteria
- Virtual environment activates cleanly and `pip list` shows all required packages installed without errors.
- `python -c "import pypdf, pandas, sentence_transformers, faiss, groq, streamlit"` succeeds.
- `.env` is excluded from `git status`.

---

## Phase 1 – Load and Clean the Data

### Task
Extract text from the five Union Budget speech PDFs (`bs202122.pdf` through `bs2025_26.pdf`), preserve paragraph numbers and PDF page numbers, clean extraction artifacts, and build a structured CSV/Excel dataset of income-tax announcements.

### Goal
Produce clean, verified, page- and paragraph-accurate raw text and a structured historical dataset (`tax_announcements.csv` / `.xlsx`) derived exclusively from the five PDFs.

### Implementation Steps
1. **Load the five PDFs** from `data/` (`bs202122.pdf`, `bs202223.pdf`, `bs2023_24.pdf`, `bs2024_25.pdf`, `bs2025_26.pdf`). Explicitly exclude any other PDFs (e.g., 2019–20 or 2020–21).
2. **Extract text page-by-page** using `pdfplumber` or `pypdf`, recording `pdf_page_number` (1-indexed) and `source_filename`.
3. **Clean extraction artifacts** without altering meaning or numbers:
   - Remove page headers/footers (e.g., standalone page numbers).
   - Fix broken line wraps and hyphenated words across line breaks.
   - Normalize whitespace and rupee symbol artifacts (e.g., `` ` `` or `Rs.` -> `₹` where appropriate, while preserving exact numeric values).
4. **Parse paragraph numbers:** Detect numbered speech paragraphs (e.g., `156.`, `157.`) and Annexure items (e.g., `A.1`, `(i)`).
5. **Filter relevant Direct Tax / Income Tax sections** (Personal Income Tax slabs, old vs. new regime, rebates, standard deduction, salaried benefits, TDS/TCS, filing/compliance).
6. **Build the structured dataset** (`data_processed/tax_announcements.csv` and `.xlsx`) using `pandas` with columns:
   - `budget_year`, `tax_category`, `announcement`, `values_and_limits`, `regime_applicability`, `paragraph_number`, `pdf_page_number`, `source_filename`
7. **Validate against original PDFs:** Spot-check at least 5 announcements per budget year against the PDF pages.

### Expected Files / Folders
- `src/ingestion/extract_and_clean.py`
- `data_processed/extracted_speeches.json`
- `data_processed/tax_announcements.csv` and `data_processed/tax_announcements.xlsx`

### Dependencies
- Phase 0 completed.

### Exit Criteria
- All 5 PDFs are processed with zero missing pages.
- Every row in `tax_announcements.csv` has a valid `budget_year`, `paragraph_number`, `pdf_page_number`, and `source_filename` matching the original PDF.

---

## Phase 2 – Chunking

### Task
Implement paragraph-aware text chunking over the cleaned budget speeches, preserving all citation and topic metadata, and export processed JSON chunks.

### Goal
Create retrieval-ready text chunks that never split tax rules or slab tables mid-thought and carry complete metadata for accurate attribution.

### Implementation Steps
1. **Implement paragraph-aware chunking** in `src/ingestion/chunker.py`:
   - **1-Paragraph = 1-Chunk** for all standard announcements (≤ 300 words) so tax rules and slab tables stay intact.
   - For oversized outliers (> 300 words, e.g., Annexure blocks), split at sentence boundaries (~250 words) with a 2-sentence overlap and prepend `[Budget YYYY-YY | tax_category | Para X]`.
2. **Attach required metadata** to every chunk:
   - `chunk_id` (unique identifier)
   - `budget_year` (e.g., `"2025-26"`)
   - `paragraph_number` (e.g., `"156"`)
   - `pdf_page_number` (e.g., `27`)
   - `source_filename` (e.g., `"bs2025_26.pdf"`)
   - `tax_category` (e.g., `"slabs"`, `"rebate"`, `"standard_deduction"`, `"tds_tcs"`, `"filing_compliance"`)
   - `eligibility_conditions` (regime applicability + key values/limits)
3. **Export and validate** `data/processed/processed_chunks.json`:
   - Verify no chunk has empty text or missing metadata fields.

### Expected Files / Folders
- `src/ingestion/chunker.py`
- `data/processed/processed_chunks.json`

### Dependencies
- Phase 1 completed (`data/processed/tax_announcements.csv` exists).

### Exit Criteria
- `data/processed/processed_chunks.json` is generated and passes schema validation (every chunk has non-empty `text` and all 7 metadata keys).
- Manual inspection confirms slab tables and key announcements remain intact.

---

## Phase 3 – Embeddings and Vector Database

### Task
Select a free, CPU-friendly embedding model, generate embeddings for all processed chunks, and store them with metadata in a lightweight local vector database.

### Goal
Build a fast, low-memory local vector index (`FAISS` or `ChromaDB`) that can be committed/packaged and loaded on Render without re-computing embeddings at runtime.

### Implementation Steps
1. **Select a free, lightweight, PyTorch-free embedding model:**
   - Use `fastembed` with `BAAI/bge-small-en-v1.5` (ONNX Runtime, 384 dimensions, runs fast on CPU, no PyTorch or API key required).
2. **Generate embeddings locally in batches** (`batch_size=32`) to keep RAM usage low.
3. **Store in ChromaDB:**
   - Persist `ChromaDB` (`PersistentClient`) under `data/Chroma/` with collection `taxsaathi_budgets` and cosine similarity (`hnsw:space = cosine`).
   - Store all metadata (`chunk_id`, `budget_year`, `paragraph_number`, `pdf_page_number`, `tax_category`, `source_filename`, `eligibility_conditions`).
4. **Resource & Storage Limits:**
   - With 249 chunks across 5 speeches, `data/Chroma/` is compact and avoids rebuilding embeddings or the index on app startup.

### Expected Files / Folders
- `src/ingestion/build_index.py`
- `data/Chroma/`

### Dependencies
- Phase 2 completed (`data/processed/processed_chunks.json` exists).

### Exit Criteria
- `data/Chroma/` exists, reopens cleanly, and `collection.count()` equals the chunk count in `processed_chunks.json` (249).

---

## Phase 4 – Retrieval

### Task
Implement hybrid retrieval combining semantic vector search (with metadata filtering) and structured CSV/Excel lookup, plus short-term conversation context for follow-up questions.

### Goal
Accurately retrieve relevant budget passages and exact multi-year comparison rows for any user query.

### Implementation Steps
1. **Implement hybrid retrieval** in `src/retrieval/retriever.py` (`TaxSaathiRetriever`):
   - Embed the user query with `BAAI/bge-small-en-v1.5` (FastEmbed, CPU/ONNX) and query `data/Chroma/` (`taxsaathi_budgets`, `n_results=5`).
   - Support metadata filtering by `budget_year` and `tax_category`.
   - Apply a minimum cosine similarity threshold (`0.45`) and out-of-range year check (`2021-22` to `2025-26`) for insufficient-result handling.
2. **Implement structured lookup** over `data/processed/tax_announcements.csv` via `pandas` for year-wise comparisons (e.g., *"How has the no-tax income limit changed over five years?"*).
3. **Support follow-up questions** using short-term `session_context` (`last_tax_category`, `last_budget_year`).

### Expected Files / Folders
- `src/retrieval/retriever.py`

### Dependencies
- Phase 1 (`data/processed/tax_announcements.csv`) and Phase 3 (`data/Chroma/`) completed.

### Exit Criteria
- Top-5 retrieved results for sample queries contain the exact expected budget year, paragraph number, PDF page number, and source filename.
- Multi-year comparison queries return aligned rows from `tax_announcements.csv`.
- Out-of-scope / unsupported queries return `status="insufficient"`.

---

## Phase 5 – Answer Generation with Groq

### Task
Integrate the Groq API (free tier) to generate plain-language explanations, illustrative examples, and paragraph-level citations grounded strictly in retrieved context.

### Goal
Deliver clear, accurate, citizen-friendly answers while respecting Groq free-tier rate limits and token budgets.

### Implementation Steps
1. **Configure Groq API securely** in `src/retrieval/config.py`:
   - Load `GROQ_API_KEY` from `.env` using `python-dotenv` (`os.getenv("GROQ_API_KEY")`).
   - Provide `.env.example` (`GROQ_API_KEY=your_groq_api_key_here`) and ensure `.env` is in `.gitignore`.
2. **Select a Groq free-tier model:**
   - Use an available free-tier model on Groq (e.g., `llama-3.1-8b-instant` for fast, low-token-cost responses or `llama-3.3-70b-versatile` for higher reasoning quality).
   - *Note:* Verify current free-tier rate limits (RPM/TPM/TPD) and model availability in the Groq Console before finalizing; never assume unlimited usage.
2. **Build a bounded prompt** in `src/retrieval/generator.py`:
   - Include only the top-$k$ retrieved chunks (e.g., `k=4–5`) and relevant structured rows to avoid unnecessary token usage.
   - Instruct the LLM to:
     - Explain in plain, simple language.
     - Provide a simple **hypothetical** illustrative example grounded only in the speech.
     - Cite every fact as `Budget YYYY–YY, Paragraph X, Page Y`.
     - State clearly if the retrieved context does not contain enough information.
3. **Handle API errors gracefully:** Add basic retry/backoff or a friendly rate-limit message if Groq free-tier limits are hit.

### Expected Files / Folders
- `src/retrieval/generator.py`

### Dependencies
- Phase 4 completed; valid `GROQ_API_KEY` in `.env`.

### Exit Criteria
- Groq API returns grounded, plain-language answers with exact `Budget YYYY–YY, Paragraph X, Page Y` citations.
- Insufficient-context queries return a clear "not in dataset" message instead of hallucinating.

---

## Phase 6 – Guardrails

### Task
Implement input and output guardrails to enforce source boundaries, prevent personalized tax calculations/advice, block prompt injections, validate citations, and append mandatory disclaimers.

### Goal
Ensure 100% compliance with all safety, legal, and accuracy rules defined in `problemstatement.txt`.

### Implementation Steps
1. **Input Guardrails** (`src/retrieval/guardrails.py` — `check_input_guardrails`):
   - **Prompt Injection Protection:** Detect and block attempts to override system instructions or bypass source restrictions.
   - **Out-of-Scope Filter:** Politely decline questions unrelated to Indian income tax announcements in the 2021–22 to 2025–26 budget speeches.
   - **No Personal Tax Calculation / Advice:** Detect requests like *"Calculate my tax"* or *"Which regime should I choose?"* and refuse personal calculation/advice while pointing to general budget announcements.
2. **Output Guardrails** (`validate_output_guardrails` & `run_guarded_pipeline`):
   - **Citation Validation:** Verify every `Budget YYYY–YY, Paragraph X` citation against retrieved chunks; flag/remove any unverified citation.
   - **Mandatory Disclaimers:** Ensure both *"Consult a tax professional for your situation."* and the *"proposals vs. final law"* notice are appended to every substantive tax response.

### Expected Files / Folders
- `src/retrieval/guardrails.py`

### Dependencies
- Phase 5 completed.

### Exit Criteria
- Prompt-injection, out-of-scope, and personal-tax-calculation test prompts are blocked/redirected as specified.
- Every substantive response includes verified citations and both mandatory disclaimers.

---

## Phase 7 – User Interface

### Task
Design the TaxSaathi frontend in **Google Stitch**, export it to `UI/`, and integrate it with a **FastAPI + Uvicorn** backend connected to the existing Phase 1–6 RAG pipeline, structured dataset, and original PDFs.

### Goal
Deliver a responsive, student-demo-ready web interface that preserves the exact Google Stitch design while powering Ask TaxSaathi and all four navigation views.

### Implementation Steps
1. **P7.1 – Google Stitch Design:**
   - Generate the UI in Google Stitch using `docs/problemStatement.md` and `docs/architecture.md` (welcome screen, 4 clickable example prompts, Ask TaxSaathi chat, 4 navigation views, expandable citations, and disclaimer footer).
2. **P7.2 – Export UI:**
   - Save the Stitch-generated HTML/CSS/JS and assets in `UI/`, with `UI/index.html` as the entry point. Use placeholder data initially.
   - Preserve the generated Stitch design exactly; do not redesign it during backend integration.
3. **P7.3 – Backend Integration:**
   - Connect the Stitch UI to **FastAPI + Uvicorn** (`src/api/main.py`).
   - Implement `GET /` (serves `UI/index.html`), `GET /health`, and `POST /api/chat` (connects input guardrails → retrieval → Groq generation → output guardrails).
4. **P7.4 – Functional Navigation:**
   - Implement all four navigation views (**Explore Budget Years**, **Compare Tax Changes**, **Explore Tax Topics**, **Budget Source Library**) using existing `tax_announcements.csv`, processed metadata, and original PDFs in `data/`.
5. **P7.5 – UI Testing:**
   - Test example prompts, chat history, follow-ups, multi-year comparisons, expandable citations (`budget_year`, `paragraph_number`, `pdf_page_number`, `source_filename`), loading/error states, and responsive behaviour.

### Expected Files / Folders
- `UI/index.html` (plus Stitch-exported CSS/JS/assets)
- `src/api/main.py`

### Dependencies
- Phases 4, 5, and 6 completed.

### Exit Criteria
- `uvicorn src.api.main:app --reload` serves `UI/index.html` at `GET /` and `GET /health` returns `200 OK`.
- `POST /api/chat` and all 4 navigation views work end-to-end with verified citations and disclaimers.

---

## Phase 8 – Testing

### Task
Write and run automated unit and integration tests covering ingestion, chunking, embeddings, retrieval, Groq generation, guardrails, historical comparisons, and end-to-end flows.

### Goal
Verify accuracy, citation integrity, and guardrail compliance before deployment.

### Implementation Steps
1. **Write unit & integration tests in `tests/`** using `pytest`:
   - `tests/test_ingestion_and_chunking.py`: Structured CSV schema (159 rows, all 5 budget years), `processed_chunks.json` (249 chunks, 7 metadata keys), and ChromaDB `data/Chroma/` count verification.
   - `tests/test_retrieval_and_guardrails.py`: Hybrid retrieval (2025–26, 5-year comparison, follow-up resolution, out-of-scope year), input guardrails (empty, prompt injection, personal tax calc/advice, unrelated), and output guardrails (fabricated citation removal, mandatory disclaimers).
   - `tests/test_api_e2e.py`: All 5 FastAPI endpoints (`GET /`, `GET /health`, `POST /api/chat`, `GET /api/announcements`, `GET /api/pdfs/{filename}`), 422 invalid payload, simulated Groq API failure, and live E2E tests for all 4 example prompts + follow-ups.
2. **Run the test suite:**
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/ -v
   ```

### Expected Files / Folders
- `tests/test_ingestion_and_chunking.py`, `tests/test_retrieval_and_guardrails.py`, `tests/test_api_e2e.py`

### Dependencies
- Phases 1–7 completed.

### Exit Criteria
- 100% of unit and guardrail tests pass (`pytest` exits with code 0).
- Zero hallucinated citations in live end-to-end smoke tests.

---

## Phase 9 – Deployment on Render

### Task
Deploy the TaxSaathi Streamlit application to Render's free tier with precomputed embeddings, secure environment variables, and memory/startup optimizations.

### Goal
Make TaxSaathi publicly accessible for demonstration on zero-cost infrastructure while accounting for free-tier constraints.

### Implementation Steps
1. **Optimize for Render Free Tier:**
   - **Precompute Locally:** `data/Chroma/` (249 chunks) and `data/processed/tax_announcements.csv` (159 rows) + the 5 PDFs in `data/` are committed to Git so Render **never** runs PDF extraction or embedding generation at startup.
   - **Memory Optimization:** `requirements.txt` uses `fastembed>=0.3.0` (ONNX Runtime) + `chromadb>=0.5.0` + `fastapi>=0.115.0` + `uvicorn>=0.30.0` (no PyTorch or Streamlit), and `src/api/main.py` initializes `TaxSaathiRetriever` once as a module-level singleton.
   - **Git Sync Note:** Always commit and push `requirements.txt`, `render.yaml`, and `data/Chroma/` to GitHub (`main`) before triggering a Render build so Render installs `chromadb` and `fastembed`.
2. **Render Configuration (`render.yaml`):**
   - **Entry Point:** `src.api.main:app`
   - **Python Version:** `3.11.9` (`PYTHON_VERSION=3.11.9`)
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn src.api.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/health`
   - **Environment Variables:** Set `GROQ_API_KEY` (secret, `sync: false`) and `GROQ_MODEL=openai/gpt-oss-20b` in Render Dashboard.
3. **Account for Free-Tier Limitations:**
   - **RAM (~512 MB):** Precomputed `data/Chroma/` + ONNX `BAAI/bge-small-en-v1.5` fits within 512 MB, though first-request model download/load may spike memory briefly.
   - **Sleeping Instances:** Render free web services spin down after 15 minutes of inactivity, causing a 30–60 second cold start.
   - **Ephemeral Disk:** Runtime writes are lost on restart; all knowledge base files (`data/`, `data/processed/`, `data/Chroma/`) are served from the Git repo.
   - **Alternatives:** If Render's 512 MB RAM or free tier is constrained, **Hugging Face Spaces (Docker/Python, 16 GB RAM free)** is a direct zero-cost alternative.
4. **Final Deployment Verification Checklist:**
   - [ ] App loads welcome screen and 4 example prompts.
   - [ ] Live query returns plain-language answer + `Budget YYYY–YY, Paragraph X, Page Y` citation.
   - [ ] Historical comparison table renders for 5-year queries.
   - [ ] Guardrails block personal tax calculation and out-of-scope queries.
   - [ ] Mandatory disclaimers appear in responses and footer.

### Expected Files / Folders
- `render.yaml` (optional) or Render Dashboard configuration

### Dependencies
- Phase 8 completed (all tests passing).

### Exit Criteria
- Live Render URL (or alternative free-tier host) passes all 5 items in the Deployment Verification Checklist.

# System Architecture: TaxSaathi

**Primary Source of Truth:** [problemStatement.md](file:///c:/Users/HP/TaxxSaathi/docs/problemStatement.md)

## 1. High-Level System Overview

TaxSaathi is a lightweight, 100% free and open-source Retrieval-Augmented Generation (RAG) application designed to explain Indian Union Budget income-tax announcements (FY **2021–22** through **2025–26**) in plain language.

The system is split into two decoupled pipelines:
1. **Offline Ingestion Pipeline:** Parses the five authoritative Union Budget speech PDFs, extracts paragraph-level text and metadata, builds a local vector index for semantic search, and curates a structured CSV/Excel dataset for accurate multi-year comparisons.
2. **Online Retrieval Pipeline:** Processes user questions in real time, applies safety and scope guardrails, retrieves relevant chunks from the vector store and/or structured rows from the CSV/Excel dataset, and generates a plain-language explanation with verified paragraph-level citations and mandatory disclaimers.

```mermaid
flowchart LR
    subgraph Offline["Offline Ingestion Pipeline"]
        PDFs["5 Union Budget PDFs<br/>(2021-22 to 2025-26)"] --> Extract["PDF Text &<br/>Metadata Extractor"]
        Extract --> Chunks["Paragraph-Aware<br/>Chunker"]
        Extract --> Struct["Structured Tax<br/>Dataset Builder"]
        Chunks --> Embed["Open-Source<br/>Embedding Model"]
        Embed --> VDB[("Local Vector DB<br/>(FAISS / ChromaDB)")]
        Struct --> CSV[("Structured Dataset<br/>(CSV / Excel)")]
    end

    subgraph Online["Online Retrieval Pipeline"]
        User["User Query<br/>(Streamlit / Gradio UI)"] --> Guard["Input Guardrails &<br/>Query Understanding"]
        Guard --> Router{"Query<br/>Router"}
        Router -->|"Semantic /<br/>Explanation"| VDB
        Router -->|"Year-Wise<br/>Comparison"| CSV
        VDB --> Context["Context Builder &<br/>Citation Validator"]
        CSV --> Context
        Context --> LLM["Free / Open-Weights LLM<br/>(Grounded Generation)"]
        LLM --> Post["Post-Processing &<br/>Disclaimer Injection"]
        Post --> UI["Final Response<br/>with Citations"]
    end
```

---

## 2. Offline Ingestion Pipeline

The Offline Ingestion Pipeline runs once (or whenever the knowledge base is updated) to transform raw government PDFs into two complementary, query-ready data stores.

```mermaid
flowchart TD
    A["Raw PDFs in data/<br/>bs202122.pdf ... bs2025_26.pdf"] --> B["PDF Loader<br/>(pypdf / pdfplumber)"]
    B --> C["Page-by-Page Text<br/>& Paragraph Parser"]
    C --> D{"Filter Relevant<br/>Direct Tax Sections"}
    D -->|"Personal Income Tax,<br/>TDS/TCS, Compliance"| E["Metadata Tagger"]
    D -->|"Non-Tax / Out of Scope"| F["Discard or Skip<br/>from Tax Index"]
    E --> G["Paragraph-Aware<br/>Chunker"]
    E --> H["Structured Extractor<br/>(pandas)"]
    G --> I["JSON Chunks with<br/>Full Metadata"]
    I --> J["Embedding Generator<br/>(all-MiniLM-L6-v2 / bge-small)"]
    J --> K[("Local Vector Index<br/>(FAISS / ChromaDB)")]
    H --> L[("Structured Dataset<br/>(tax_announcements.csv / .xlsx)")]
```

### 2.1 Component Responsibilities & Data Flow

1. **Authoritative Source Ingestion (`data/`)**
   - **Inputs:** Exclusively the five Union Budget speech PDFs:
     - `bs202122.pdf` (Budget 2021–22)
     - `bs202223.pdf` (Budget 2022–23)
     - `bs2023_24.pdf` (Budget 2023–24)
     - `bs2024_25.pdf` (Budget 2024–25)
     - `bs2025_26.pdf` (Budget 2025–26)
   - **Exclusion:** Any other budget files (e.g., 2019–20, 2020–21) are strictly excluded.

2. **PDF Processing & Text Extraction**
   - Uses free Python libraries (`pypdf` or `pdfplumber`) to extract text page by page while preserving exact **PDF page numbers** and **original paragraph numbers** (e.g., `156.`, `157.`).
   - Cleans hyphenation and header/footer artifacts without altering figures, tax rates, or legal phrasing.

3. **Metadata Extraction**
   - Every extracted passage is tagged with structured metadata:
     - `budget_year`: e.g., `"2025-26"`
     - `source_filename`: e.g., `"bs2025_26.pdf"`
     - `pdf_page_number`: Exact page number in the PDF
     - `paragraph_number`: Original speech paragraph number (or Annexure item ID)
     - `tax_category`: e.g., `slabs`, `rebate`, `standard_deduction`, `tds_tcs`, `regime_comparison`, `filing_compliance`, `salaried_benefits`
     - `eligibility_conditions`: Regime applicability (Old vs. New), taxpayer type (salaried, senior citizen, etc.), or income thresholds.

4. **Paragraph-Aware Chunking**
   - Splits text along **paragraph boundaries** rather than arbitrary fixed character counts so no tax rule or slab table is cut in half.
   - Adds a small contextual overlap (e.g., section heading + preceding sentence) when a paragraph exceeds the embedding model's token limit.
   - Outputs intermediate `processed_chunks.json` for transparency and debugging.

5. **Embeddings Generation & Vector Storage**
   - Generates dense vector embeddings using a free, local open-source model (`sentence-transformers/all-MiniLM-L6-v2` or `BAAI/bge-small-en-v1.5`).
   - Stores vectors and their full metadata in a lightweight local vector database (**FAISS** or **ChromaDB**), enabling fast semantic search with metadata filtering (e.g., `budget_year == "2025-26"`).

6. **Structured Income-Tax Dataset Preparation**
   - Uses `pandas` to build a clean, human-verifiable CSV/Excel file (`tax_announcements.csv` / `.xlsx`) containing key quantitative facts across all five years:
     - Tax slabs & rates (Old vs. New Regime)
     - Rebate / no-tax income limits
     - Standard deduction & family pension deduction limits
     - TDS/TCS thresholds and rate changes
     - Exact `budget_year`, `paragraph_number`, and `pdf_page_number` for every row.

---

## 3. Online Retrieval Pipeline

The Online Retrieval Pipeline handles live user interactions, ensuring every answer is grounded, cited, plain-language, and compliant with all guardrails.

```mermaid
flowchart TD
    A["User Query +<br/>Chat History"] --> B["Guardrail & Scope Check<br/>(Prompt Injection / Out-of-Scope /<br/>Personal Tax Calc)"]
    B -->|"Blocked / Out-of-Scope"| C["Polite Refusal<br/>with Scope Explanation"]
    B -->|"Valid Query"| D["Query Understanding &<br/>Follow-Up Resolution"]
    D --> E{"Hybrid Retrieval<br/>Router"}
    E -->|"Semantic / Concept"| F["Vector DB Search<br/>(with Metadata Filters)"]
    E -->|"Multi-Year / Numeric<br/>Comparison"| G["Structured CSV/Excel<br/>Lookup (pandas)"]
    F --> H["Context Construction &<br/>Citation Verification"]
    G --> H
    H --> I{"Sufficient Evidence<br/>Found?"}
    I -->|"No"| J["Uncertainty Response:<br/>Not in 5-Year Dataset"]
    I -->|"Yes"| K["Grounded LLM Generation<br/>(Plain Language + Examples)"]
    K --> L["Citation Formatter &<br/>Mandatory Disclaimers"]
    L --> M["UI Response<br/>(Answer + Table + Sources)"]
```

### 3.1 Component Responsibilities & Data Flow

1. **User Query Processing & Guardrails**
   - **Prompt Injection Protection:** Strips or ignores any user instructions attempting to override system rules or source boundaries.
   - **Out-of-Scope Filtering:** Politely declines queries unrelated to Indian income tax announcements in the 2021–22 to 2025–26 budget speeches.
   - **No Personal Tax Calculation / Advice:** If a user asks *"Calculate my tax for ₹14 lakh"* or *"Which regime should I choose?"*, the system refuses to compute personal liability or give advice, and instead explains the relevant budget announcements and regimes.

2. **Query Understanding & Follow-Up Resolution**
   - Uses short-term conversational memory (last 3–5 turns) to resolve follow-up questions (e.g., *"What was the previous limit?"* -> resolves to the topic and year discussed in the prior turn).
   - Extracts target `budget_year`(s) and `tax_category` for metadata filtering.

3. **Hybrid Retrieval (RAG + Structured Data)**
   - **Vector Database Retrieval:** Performs semantic similarity search over `FAISS` / `ChromaDB` with optional metadata filters (`budget_year`, `tax_category`) to fetch top-$k$ relevant paragraphs.
   - **Structured Dataset Lookup:** For year-wise comparisons (e.g., *"How has the no-tax income limit changed over five years?"*), queries `tax_announcements.csv` via `pandas` to retrieve exact, aligned figures across 2021–22 to 2025–26 without risking LLM arithmetic or omission errors.
   - **Combining Both:** Structured rows provide exact historical tables, while vector-retrieved paragraphs provide the surrounding policy rationale, conditions, and exact citations.

4. **Context Construction & Citation Validation**
   - Assembles retrieved passages and structured rows into a bounded prompt context.
   - **Citation Validation:** Every factual statement must map directly to a retrieved chunk's `budget_year`, `paragraph_number`, and `pdf_page_number`. Any citation not present in the retrieved context is stripped/rejected.
   - **Uncertainty Handling:** If retrieval returns no relevant passages above the similarity threshold, the system outputs a clear message stating that the five budget speeches do not contain sufficient information.

5. **LLM-Based Plain-Language Generation**
   - Uses a free/open-weights LLM (e.g., local **Ollama** running Llama 3 / Mistral / Qwen, or a free-tier API) with a strict system prompt:
     - Explain in simple, everyday language.
     - Include key announcements, figures, and eligibility conditions.
     - Provide a simple, **hypothetical** illustrative example grounded only in the speech (never personalized).
     - Format citations as: `Budget YYYY–YY, Paragraph X, Page Y`.

6. **Final Response Delivery & Mandatory Disclaimers**
   - **Answer Presentation (Streamlit / Gradio UI):**
     - **Welcome Screen:** Displays *TaxSaathi* and tagline *"Making India's Budget Tax Announcements Easier to Understand."* with 4 clickable example prompts.
     - **Five Core UI/UX Views (reusing the existing RAG pipeline, `tax_announcements.csv`, and `data/` PDFs):**
       1. **Ask TaxSaathi:** AI-powered conversational interface with context-aware follow-ups.
       2. **Explore Budget Years:** Browse announcements by financial year (2021–22 to 2025–26) from `tax_announcements.csv`.
       3. **Compare Tax Changes:** Compare income-tax announcements across selected budget years in a structured table.
       4. **Explore Tax Topics:** Browse announcements by `tax_category` (slabs, rebates, standard deduction, TDS/TCS, compliance).
       5. **Budget Source Library:** Access the five original budget PDFs in `data/` with exact paragraph and page references.
     - **Structured Output:** Simple explanation, key announcements, hypothetical example, and a **Historical Comparison Table** when comparing multiple years.
     - **Source Reference Section:** Lists exact budget year, paragraph number, and PDF page number.
   - **Mandatory Disclaimers:** Every substantive tax-related response appends:
     1. *"Budget speech announcements are proposals or statements made at the time of the speech and may differ from the final law. Refer to the applicable enacted law for the final legal position."*
     2. *"Consult a tax professional for your situation."*

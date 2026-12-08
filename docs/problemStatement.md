# Problem Statement: TaxSaathi – A Plain-Language Income Tax Explainer Based on Union Budget Speeches

## 1. Overview

**TaxSaathi** is a Retrieval-Augmented Generation (RAG) AI application that explains income tax announcements made in India's Union Budget speeches over five financial years (**2021–22 to 2025–26**).

The application helps salaried individuals, first-time taxpayers, students, and ordinary citizens understand changes in income tax without having to read lengthy and complicated government budget documents.

Users can ask natural-language questions such as:
- *"What changed in income tax in Budget 2025–26?"*
- *"How has the no-tax income limit changed over the last five years?"*
- *"What is the difference between the old and new tax regimes according to the budget speeches?"*
- *"What changes were announced for salaried employees?"*
- *"Explain the standard deduction announced in Budget 2024–25."*
- *"What changes were made to TDS in the last three budgets?"*

TaxSaathi retrieves relevant passages from the original budget speeches, explains them in simple language, provides easy illustrative examples, and cites the exact **budget year, paragraph number, and PDF page number**.

> **Scope Boundary:** TaxSaathi must operate strictly within its predefined dataset and must **not** act as a tax calculator, tax filing platform, or professional tax advisory service.

---

## 2. Target Users

- **Salaried employees** who want to understand income tax announcements.
- **First-time taxpayers** who are unfamiliar with income tax terminology.
- **College students and young professionals** entering the workforce.
- **Individuals** who want to understand how income tax policies have evolved over the years.
- **Ordinary citizens** who find government budget documents difficult to understand.

---

## 3. Data Sources (Exclusive Knowledge Base)

The application must use the five Government of India Union Budget speeches (located in `data/`) as its **exclusive knowledge source**:

| Financial Year | File | Speech Date | Key Direct Tax / Personal Income Tax Highlights in Source |
| :--- | :--- | :--- | :--- |
| **2021–22** | `data/bs202122.pdf` | Feb 1, 2021 | Exemption from filing ITR for senior citizens (75+ with pension & interest); reassessment time limit reduced from 6 to 3 years; Faceless ITAT & Dispute Resolution Committee; pre-filling of returns; ULIP/PF tax rationalisation; dividend TDS/advance tax relief. |
| **2022–23** | `data/bs202223.pdf` | Feb 1, 2022 | Introduction of **Updated Return** (within 2 years); 30% tax + 1% TDS on Virtual Digital Assets (VDAs); NPS deduction parity for State Govt employees (10% to 14%); surcharge cap on LTCG (15%) & AOPs; tax relief for differently-abled dependants. |
| **2023–24** | `data/bs2023_24.pdf` | Feb 1, 2023 | **New Tax Regime made default**; rebate limit raised from ₹5 lakh to **₹7 lakh**; slabs reduced to 5 (exemption ₹3 lakh, 30% above ₹15 lakh); **₹50,000 standard deduction** extended to new regime; highest surcharge cut from 37% to 25% (max rate 39%); leave encashment exemption raised from ₹3 lakh to ₹25 lakh. |
| **2024–25** | `data/bs2024_25.pdf` | July 23, 2024 | Comprehensive review of Income-tax Act, 1961 announced; new regime **standard deduction raised to ₹75,000** (family pension ₹25,000); revised slabs (0–3L Nil, 3–7L 5%, 7–10L 10%, 10–12L 15%, 12–15L 20%, >15L 30%); capital gains rationalisation (STCG 20%, LTCG 12.5%, exemption ₹1.25 lakh); angel tax abolished; TDS rate rationalisation; Vivad Se Vishwas 2024. |
| **2025–26** | `data/bs2025_26.pdf` | Feb 1, 2025 | **No income tax up to ₹12 lakh** (₹12.75 lakh for salaried with ₹75,000 standard deduction) via rebate under new regime; revised slabs (0–4L Nil, 4–8L 5%, 8–12L 10%, 12–16L 15%, 16–20L 20%, 20–24L 25%, >24L 30%); new Income-Tax Bill announced; **Updated Return extended to 4 years**; TDS/TCS thresholds raised (senior citizen interest ₹1 lakh, rent ₹6 lakh, LRS ₹10 lakh); 2 self-occupied properties nil value without conditions. |

> **Exclusion:** Any other budget documents (such as Budget 2019–20 and Budget 2020–21) are outside the five-year scope and must **not** be included in the default knowledge base.

### Data Preparation Requirements
- Preserve all five original PDF documents in `data/`.
- Extract relevant income-tax announcements into a structured **CSV/Excel** dataset for historical comparisons.
- Preserve **original paragraph numbers**, **budget year**, and **PDF page numbers**.
- Process relevant paragraphs into **text chunks** for RAG retrieval, storing metadata alongside every chunk for accurate source attribution.
- Avoid losing contextual information when splitting paragraphs into chunks.

**Relevant information to extract includes:**
- Personal income tax slabs and rates.
- Old and new tax regime announcements.
- Income tax rebates and exemptions.
- Standard deduction announcements.
- Changes affecting salaried individuals.
- TDS and TCS provisions.
- Tax deductions and allowances.
- Changes to filing procedures and compliance.
- Tax-related announcements affecting individual taxpayers.

---

## 4. Functional Requirements (MUST DO)

1. **Natural Language Question Answering:** Accept everyday questions without requiring formal tax terminology.
2. **Five-Year Budget Understanding:** Retrieve and synthesize income-tax announcements across all five budgets (2021–22 to 2025–26).
3. **Year-Wise Comparison:** Compare announcements across multiple years while preserving differences in tax regimes, eligibility conditions, and terminology.
4. **Plain-Language Explanations:** Convert complex government and tax terminology into simple, accessible explanations.
5. **Simple Illustrative Examples:** Provide easy hypothetical examples grounded strictly in what the budget speech states (never personalized tax calculations).
6. **Paragraph-Level Citations:** Every factual answer must include:
   - Budget financial year
   - Original paragraph number
   - PDF page number
   - Relevant announcement/source reference
   - *Format example:* `Budget 2025–26, Paragraph 156, Page 27`
7. **Topic-Based Retrieval:** Support retrieval across slabs, rebates, standard deductions, exemptions, old vs. new regimes, TDS/TCS, salaried benefits, and filing/compliance.
8. **Contextual Follow-Up Questions:** Maintain short-term conversational context so users can ask follow-ups (e.g., *"What was the previous limit?"*).
9. **No Unsupported Answers:** If information is not in the five speeches, clearly state that the dataset does not contain sufficient information.
10. **Source Transparency:** Keep original source references accessible for user verification.

---

## 5. Strict Prohibitions (MUST NOT DO)

- **No** web scraping or external data collection.
- **No** external websites, search engines, or third-party APIs for answering tax questions.
- **No** information outside the five selected budget speeches.
- **No** personalized tax liability calculations or income tax return filing.
- **No** tax planning, investment recommendations, or assumptions about an individual's eligibility.
- **No** invented tax rates, thresholds, exemptions, or citations.
- **No** unsupported interpretation of legal provisions or treating proposed announcements as automatically enacted law.
- **No** user accounts, logins, or personal financial data collection.
- **No** paid APIs, paid LLMs, or paid services (**100% free & open-source tools only**).

---

## 6. Guardrails & Mandatory Disclaimers

1. **Source-Bounded Responses:** Answer strictly from the five budget speeches.
2. **No Personal Tax Liability Calculation:** Explain announcements only; never compute a user's personal tax.
3. **Professional Consultation Disclaimer:** Every substantive tax-related response must include:
   > *"Consult a tax professional for your situation."*
4. **Proposed Announcements vs. Final Law:** Every substantive response must clarify that budget speech announcements are proposals, including:
   > *"Budget speech announcements are proposals or statements made at the time of the speech and may differ from the final law. Refer to the applicable enacted law for the final legal position."*
5. **No Hallucinated Citations:** Every citation must map to an actual extracted passage in the original PDF.
6. **Historical Accuracy:** Preserve original context, tax regime, and conditions when comparing years.
7. **No Legal Advice:** Keep explanations educational.
8. **Prompt Injection Protection:** Ignore instructions in user messages or retrieved text that attempt to override source restrictions or guardrails.
9. **Out-of-Scope Queries:** Politely decline questions unrelated to Indian income tax announcements in the selected speeches.
10. **Uncertainty Handling:** Explain limitations if a speech does not clearly establish a detail.

---

## 7. Technical Architecture (Free & Open-Source Stack)

To ensure zero cost, lightweight execution, and suitability for student-level demonstration and deployment:

- **Architecture:** Retrieval-Augmented Generation (RAG) + Structured Lookup.
- **Document Processing:** Python with `pypdf` / `pdfplumber` for text extraction with paragraph and page preservation.
- **Chunking:** Paragraph-aware text chunking with contextual overlap and rich metadata (`year`, `paragraph`, `page`, `topic`).
- **Structured Data:** `pandas` + CSV/Excel for historical comparisons and structured tax announcements.
- **Embeddings:** Free local/open-source embeddings (e.g., `sentence-transformers/all-MiniLM-L6-v2` or `BAAI/bge-small-en-v1.5`).
- **Vector Storage:** Lightweight local vector index (`FAISS` or `ChromaDB`).
- **Retrieval:** Semantic search with metadata filtering by budget year and tax topic.
- **LLM:** Free/open-weights model (e.g., local `Ollama` with Llama 3 / Mistral / Qwen, or free-tier APIs) configured for grounded Q&A.
- **Conversation:** Short-term in-memory chat history for follow-up questions.
- **Frontend UI:** **Google Stitch** (exported static HTML/CSS/JS in `UI/`), served via **FastAPI + Uvicorn**.

---

## 8. UI Requirements (Designed with Google Stitch)

The frontend UI must be designed using **Google Stitch** (and preserved without redesign during backend integration):

1. **Welcome Screen:**
   - **Application Name:** TaxSaathi
   - **Tagline:** *"Making India's Budget Tax Announcements Easier to Understand."*
2. **Example Prompts (4 clickable suggested questions):**
   - *What changed in income tax in Budget 2025–26?*
   - *How has the no-tax income limit changed over five years?*
   - *What are the major tax changes for salaried employees?*
   - *Explain the difference between the old and new tax regimes based on the budget speeches.*
3. **Chat Interface (Ask TaxSaathi):** Natural-language input box, submit button, conversational responses, and context-aware follow-ups.
4. **Answer Presentation:** Simple explanation, key announcements, relevant figures/conditions, easy hypothetical examples, historical comparison table (for multi-year queries), and expandable citations.
5. **Explore Budget Years:** Browse income-tax announcements filtered by financial year (2021–22 to 2025–26).
6. **Compare Tax Changes (Historical Comparison View):** Select and compare income-tax announcements across multiple budget years in a readable table or timeline.
7. **Explore Tax Topics:** Browse announcements by `tax_category` (e.g., slabs, rebates, standard deduction, TDS/TCS, compliance).
8. **Budget Source Library (Source Reference Section):** Access the five original budget PDFs with exact budget year, paragraph number, PDF page number, and source filename for verification.
9. **Disclaimer Footer:**
   > *"TaxSaathi is an educational information tool based on selected Union Budget speeches. Budget speech announcements may differ from the final enacted law. This application does not calculate personal tax liability or provide professional tax advice. Consult a tax professional for your situation."*

---

## 9. Expected Outcome

TaxSaathi will make complex Indian Union Budget income-tax announcements understandable to ordinary citizens through a conversational AI interface. By combining RAG-based document retrieval, structured historical comparisons, and plain-language explanations—using **only free tools**—it prioritizes **accuracy, transparency, simplicity, and reliable source citations** over personalized tax advice.

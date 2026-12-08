"""Phase 3: Generate embeddings with FastEmbed (ONNX, CPU) and store in ChromaDB under data/Chroma/."""

import argparse
import json
from pathlib import Path
from typing import Any

import chromadb
from fastembed import TextEmbedding

BASE_DIR = Path(__file__).resolve().parents[2]
CHUNKS_PATH = BASE_DIR / "data" / "processed" / "processed_chunks.json"
CHROMA_DIR = BASE_DIR / "data" / "Chroma"
COLLECTION_NAME = "taxsaathi_budgets"
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"


def load_chunks(path: Path) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_chroma_index(force: bool = False) -> None:
    chunks = load_chunks(CHUNKS_PATH)
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))

    existing_names = [c.name for c in client.list_collections()]
    if COLLECTION_NAME in existing_names and not force:
        col = client.get_collection(name=COLLECTION_NAME)
        if col.count() == len(chunks):
            print(f"ChromaDB collection '{COLLECTION_NAME}' already indexed ({col.count()} chunks). Skipping rebuild.")
            return

    if COLLECTION_NAME in existing_names:
        client.delete_collection(name=COLLECTION_NAME)

    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    print(f"Loading FastEmbed model: {EMBEDDING_MODEL} (CPU / ONNX)...")
    embedder = TextEmbedding(model_name=EMBEDDING_MODEL)

    texts = [c["text"] for c in chunks]
    ids = [c["metadata"]["chunk_id"] for c in chunks]
    metadatas = [c["metadata"] for c in chunks]

    print(f"Generating embeddings for {len(texts)} chunks...")
    embeddings = [vec.tolist() for vec in embedder.embed(texts, batch_size=32)]

    collection.add(
        ids=ids,
        embeddings=embeddings,
        documents=texts,
        metadatas=metadatas,
    )
    print(f"Indexed {collection.count()} chunks into {CHROMA_DIR}")


def verify_and_test_query() -> None:
    """Reopen ChromaDB from disk, verify count, and test a Budget 2025-26 query."""
    chunks = load_chunks(CHUNKS_PATH)
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    collection = client.get_collection(name=COLLECTION_NAME)

    count = collection.count()
    assert count == len(chunks), f"Count mismatch: ChromaDB={count}, JSON={len(chunks)}"
    print(f"\nVerification passed: reopened ChromaDB at {CHROMA_DIR} with {count} chunks.")

    embedder = TextEmbedding(model_name=EMBEDDING_MODEL)
    query = "What changed in income tax in Budget 2025-26?"
    q_vec = next(embedder.embed([query])).tolist()

    results = collection.query(
        query_embeddings=[q_vec],
        n_results=3,
        where={"budget_year": "2025-26"},
        include=["documents", "metadatas", "distances"],
    )

    print(f"\nTest Query: '{query}' (filtered to budget_year='2025-26')")
    for i in range(len(results["ids"][0])):
        dist = results["distances"][0][i]
        similarity = round(1.0 - dist, 4)
        meta = results["metadatas"][0][i]
        doc = results["documents"][0][i][:180].replace("\n", " ")
        print(
            f"  {i+1}. [Score: {similarity}] Budget {meta['budget_year']}, "
            f"Para {meta['paragraph_number']}, Page {meta['pdf_page_number']} "
            f"({meta['source_filename']} | {meta['tax_category']})\n"
            f"     \"{doc}...\""
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Force rebuild of ChromaDB index")
    args = parser.parse_args()

    build_chroma_index(force=args.force)
    verify_and_test_query()

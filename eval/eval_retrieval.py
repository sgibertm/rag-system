# eval_retrieval.py: Experiments 1 and 2, how good is the search?
# For every question we look for the TOP_K chunks closest to it and check if
# one of them comes from the right page (the "pages" field in questions.json).
# - Hit@3: % of questions with the right page in the first 3 chunks
# - Hit@5: % of questions with the right page in the first 5 chunks
# Only the answerable questions count: the others have no right page.
# 
# Run from the repo root, with the PDFs in data/pdfs/:
#   python -m eval.eval_retrieval embeddings  for Experiment 1: compare embedding models (chunking fixed)
#   python -m eval.eval_retrieval chunking    for Experiment 2: compare chunk sizes (best embedding)
#   python -m eval.eval_retrieval save        for Experiment 3: saves eval/data/retrieved.json for eval_llm.py
#   python -m eval.eval_retrieval embeddings eval/data/questions_multilingual.json

import csv
import json
import os
import platform
import sys
import time
from dataclasses import asdict

import numpy as np
from sentence_transformers import SentenceTransformer

from backend.chunking import chunk_document
from backend.pdf_loader import load_pdf

PDF_DIR = "data/pdfs"
QUESTIONS = "eval/data/questions.json"
RESULTS = "eval/results/results_retrieval.csv"
RETRIEVED = "eval/data/retrieved.json"

# Embedding models to compare: name to (prefix for the question, prefix for the chunks)
# e5 needs "query: " / "passage: ", bge recommends an instruction before the question
EMBEDDING_MODELS = {
    "sentence-transformers/all-MiniLM-L6-v2": ("", ""),
    "BAAI/bge-small-en-v1.5": ("Represent this sentence for searching relevant passages: ", ""),
    "intfloat/multilingual-e5-small": ("query: ", "passage: "),   # multilingual
}

# Chunking: (chunk_size, overlap) in characters
FIXED_CHUNKING = (800, 150)                                       # Experiment 1
CHUNK_CONFIGS = [(400, 80), (800, 150), (1000, 200), (1500, 300)]  # Experiment 2 (1000/200 = the app)

# Fill these with the winners of Experiments 1 and 2 (used by "chunking" and "save")
BEST_EMBEDDING = "intfloat/multilingual-e5-small"
BEST_CHUNKING = (800, 150)

TOP_K = 5


# Loading
def load_questions(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_documents(questions):
    # Reads every PDF of the questions only once: name to (doc_id, pages)
    names = []
    for question in questions:
        if question["document"] not in names:
            names.append(question["document"])

    documents = {}
    for name in sorted(names):
        path = os.path.join(PDF_DIR, name)
        if not os.path.exists(path):
            print("Missing PDF:", path)
            sys.exit(1)
        documents[name] = load_pdf(path)
    return documents


# Index
def build_index(model, prefix, documents, chunk_size, overlap):
    # Chunks and embeds every document: name to (chunks, vectors)
    index = {}
    for name, (doc_id, pages) in documents.items():
        chunks = chunk_document(pages, doc_id, chunk_size, overlap)

        texts = []
        for chunk in chunks:
            texts.append(prefix + chunk.text)

        # normalize_embeddings: length 1, so cosine similarity = dot product
        vectors = model.encode(texts, normalize_embeddings=True, batch_size=32, show_progress_bar=False)
        index[name] = (chunks, vectors)
    return index


def search(model, prefix, question, chunks, vectors):
    # Returns the TOP_K chunks closest to the question, the best first
    query_vector = model.encode(prefix + question, normalize_embeddings=True)
    similarities = vectors @ query_vector
    best = np.argsort(-similarities)[:TOP_K]   # positions sorted from most to least similar

    results = []
    for position in best:
        results.append(chunks[position])
    return results


# Metrics
def is_hit(chunks, right_pages, k):
    # True if one of the first k chunks comes from a right page
    for chunk in chunks[:k]:
        if chunk.page in right_pages:
            return True
    return False


# Experiment
def evaluate(model_name, chunk_size, overlap, questions, documents):
    # Runs one configuration and returns its metrics
    model = SentenceTransformer(model_name)
    query_prefix, chunk_prefix = EMBEDDING_MODELS[model_name]
    model.encode("warm up")   # the first call is slow, so it is not timed

    # Prepare the documents (the time the student waits after uploading)
    start = time.perf_counter()
    index = build_index(model, chunk_prefix, documents, chunk_size, overlap)
    prep_seconds = time.perf_counter() - start

    # Ask the questions
    hits3 = 0
    hits5 = 0
    counted = 0
    query_seconds = 0
    retrieved = {}   # question id to the chunks found (for eval_llm.py)

    for question in questions:
        chunks, vectors = index[question["document"]]

        start = time.perf_counter()
        found = search(model, query_prefix, question["question"], chunks, vectors)
        query_seconds += time.perf_counter() - start

        retrieved[str(question["id"])] = []
        for chunk in found:
            retrieved[str(question["id"])].append(asdict(chunk))

        if question["answerable"] and question["pages"]:
            counted += 1
            if is_hit(found, question["pages"], 3):
                hits3 += 1
            if is_hit(found, question["pages"], 5):
                hits5 += 1

    n_chunks = 0
    for chunks, vectors in index.values():
        n_chunks += len(chunks)

    return {
        "questions": counted,
        "hit3": hits3 / counted,
        "hit5": hits5 / counted,
        "prep_seconds": prep_seconds,
        "query_ms": query_seconds / len(questions) * 1000,
        "chunks": n_chunks,
        "retrieved": retrieved,
    }


# Results
def save_row(label, model_name, chunk_size, overlap, result):
    # Adds one line to the CSV (the header is written only the first time)
    new_file = not os.path.exists(RESULTS)
    with open(RESULTS, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")   # ";" so Excel in Spanish opens it correctly
        if new_file:
            writer.writerow(["experiment", "embedding_model", "chunk_size", "overlap", "questions",
                             "hit@3", "hit@5", "prep_seconds", "avg_query_ms", "chunks"])
        writer.writerow([label, model_name, chunk_size, overlap, result["questions"],
                         round(result["hit3"], 3), round(result["hit5"], 3),
                         round(result["prep_seconds"], 1), round(result["query_ms"], 1), result["chunks"]])


# Main
if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    questions_path = sys.argv[2] if len(sys.argv) > 2 else QUESTIONS

    if mode == "embeddings":
        experiments = []
        for model_name in EMBEDDING_MODELS:
            experiments.append((model_name, FIXED_CHUNKING))
    elif mode == "chunking":
        experiments = []
        for chunking in CHUNK_CONFIGS:
            experiments.append((BEST_EMBEDDING, chunking))
    elif mode == "save":
        experiments = [(BEST_EMBEDDING, BEST_CHUNKING)]
    else:
        print("Use: python -m eval.eval_retrieval embeddings | chunking | save [questions file]")
        sys.exit(1)

    # Name in the CSV file: "embeddings", "chunking" or "save (questions_multilingual)"
    label = mode
    if questions_path != QUESTIONS:
        label = f"{mode} ({os.path.basename(questions_path).replace('.json', '')})"

    questions = load_questions(questions_path)
    documents = load_documents(questions)

    # The assignment asks to always write down the hardware
    print("Hardware:", platform.platform(), "|", platform.processor(), "| CPUs:", os.cpu_count())

    for model_name, (chunk_size, overlap) in experiments:
        result = evaluate(model_name, chunk_size, overlap, questions, documents)
        save_row(label, model_name, chunk_size, overlap, result)

        print(f"{model_name} | chunks {chunk_size}/{overlap} | "
              f"Hit@3 {result['hit3']:.3f} | Hit@5 {result['hit5']:.3f} | "
              f"prep {result['prep_seconds']:.1f} s | query {result['query_ms']:.1f} ms | "
              f"{result['chunks']} chunks")

        if mode == "save":
            with open(RETRIEVED, "w", encoding="utf-8") as f:
                json.dump(result["retrieved"], f, ensure_ascii=False)
            print("Saved", RETRIEVED, "for eval_llm.py")
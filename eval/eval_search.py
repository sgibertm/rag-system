# eval_search.py: do our optional search features really help?
# Measures tokens 3 and 4 of the assignment (hybrid search and re-ranking).
# Unlike eval_retrieval.py, it uses the REAL pipeline of the app
#
# We compare 5 ways of searching:
# - Vector:   only embeddings (same meaning)
# - BM25:     only keywords (exact words like "TMR0IF" or "VDD")
# - Hybrid:   both, combined with RRF (what the app uses)
# - Vector + re-ranking and Hybrid + re-ranking: a cross-encoder reorders the results
# Same metrics as eval_retrieval.py: Hit@3, Hit@5 and time per question.
#
# Run from the repo root, with the PDFs in data/pdfs/:
#   python -m eval.eval_search

import csv
import json
import os
import platform
import time

from backend import config
from backend.pipeline import RAGPipeline

PDF_DIR = "data/pdfs"
QUESTIONS = "eval/data/questions.json"
RESULTS = "eval/results/results_search.csv"
DB_PATH = "data/chroma/eval"   # own database for the evaluation (inside data/chroma/, ignored by git)

# Ways of searching to compare: (name, mode, rerank)
SEARCHES = [
    ("Vector", "vector", False),
    ("BM25", "bm25", False),
    ("Hybrid", "hybrid", False),
    ("Vector + re-ranking", "vector", True),
    ("Hybrid + re-ranking", "hybrid", True),
]

TOP_K = 5


# Loading
def load_answerable_questions(path):
    # Only the answerable questions have a right page to find
    with open(path, encoding="utf-8") as f:
        questions = json.load(f)

    answerable = []
    for question in questions:
        if question["answerable"] and question["pages"]:
            answerable.append(question)
    return answerable


def index_documents(pipeline, questions):
    # Loads every PDF of the questions into the app pipeline: name to doc_id
    names = []
    for question in questions:
        if question["document"] not in names:
            names.append(question["document"])

    doc_ids = {}
    for name in sorted(names):
        start = time.perf_counter()
        info = pipeline.ingest(os.path.join(PDF_DIR, name), name)
        doc_ids[name] = info["doc_id"]
        print(f"Indexed {name}: {info['n_pages']} pages, {info['n_chunks']} chunks, "
              f"{time.perf_counter() - start:.1f} s")
    return doc_ids


# Metrics
def is_hit(chunks, right_pages, k):
    # True if one of the first k chunks comes from a right page
    for chunk in chunks[:k]:
        if chunk.page in right_pages:
            return True
    return False


# Experiment
def evaluate(pipeline, doc_ids, questions, mode, rerank):
    # Asks every question with one way of searching and returns its metrics
    first = questions[0]
    pipeline.retrieve(first["question"], doc_ids[first["document"]], TOP_K, mode, rerank)   # warm-up, not timed

    hits3 = 0
    hits5 = 0
    seconds = 0
    for question in questions:
        start = time.perf_counter()
        chunks = pipeline.retrieve(question["question"], doc_ids[question["document"]], TOP_K, mode, rerank)
        seconds += time.perf_counter() - start

        if is_hit(chunks, question["pages"], 3):
            hits3 += 1
        if is_hit(chunks, question["pages"], 5):
            hits5 += 1

    return {
        "hit3": hits3 / len(questions),
        "hit5": hits5 / len(questions),
        "query_ms": seconds / len(questions) * 1000,
    }


# Results
def save_rows(rows):
    with open(RESULTS, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")   # ";" so Excel in Spanish opens it correctly
        writer.writerow(["search", "mode", "rerank", "questions", "hit@3", "hit@5", "avg_query_ms"])
        writer.writerows(rows)


# Main
if __name__ == "__main__":
    questions = load_answerable_questions(QUESTIONS)

    # The assignment asks to always write down the hardware
    print("Hardware:", platform.platform(), "|", platform.processor(), "| CPUs:", os.cpu_count())
    print(f"Settings: chunks {config.CHUNK_SIZE}/{config.OVERLAP} | {config.EMBEDDING_MODEL} | "
          f"re-ranker {config.RERANK_MODEL}")

    pipeline = RAGPipeline(db_path=DB_PATH)
    doc_ids = index_documents(pipeline, questions)

    rows = []
    for name, mode, rerank in SEARCHES:
        result = evaluate(pipeline, doc_ids, questions, mode, rerank)
        rows.append([name, mode, "yes" if rerank else "no", len(questions),
                     round(result["hit3"], 3), round(result["hit5"], 3), round(result["query_ms"], 1)])
        print(f"{name:20} | Hit@3 {result['hit3']:.3f} | Hit@5 {result['hit5']:.3f} | "
              f"{result['query_ms']:.1f} ms per question")

    save_rows(rows)
    print("Saved", RESULTS)
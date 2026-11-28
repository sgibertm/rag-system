"""
eval_llm.py: Experiment 3 (compare local LLMs).
Reads the chunks that eval_retrieval.py saved in eval/retrieved.json.

Run from the repo root:
  python -m eval.eval_llm            -> asks every question to every model, saves eval/results_llm.csv
  python -m eval.eval_llm summary    -> prints accuracy, abstention and latency per model
"""
import csv
import json
import os
import platform
import sys

from backend.llm import generate, LLMError
from backend.prompts import build_rag_messages, clean_answer, is_abstention
from backend.schemas import Chunk

# Models to compare (change them if computer cannot run)
MODELS = ["qwen2.5:3b", "llama3.2:3b"]
TOP_K = 5
TEMPERATURE = 0.1

QUESTIONS = "eval/questions.json"
RETRIEVED = "eval/retrieved.json"
RESULTS = "eval/results_llm.csv"
DELIM = ";"  # Excel in Spanish opens ";" files correctly


if len(sys.argv) > 1 and sys.argv[1] == "summary":
    # Reads the CSV after the manual grading
    rows = list(csv.DictReader(open(RESULTS, encoding="utf-8-sig"), delimiter=DELIM))
    for model in sorted({r["model"] for r in rows}):
        mine = [r for r in rows if r["model"] == model]

        # Separate answerable and unanswerable questions for evaluation
        answerable = [r for r in mine if r["answerable"] == "yes"]
        unanswerable = [r for r in mine if r["answerable"] == "no"]

        # Calculate accuracy using only manually graded answerable questions
        graded = [float(r["score"].replace(",", ".")) for r in answerable if r["score"].strip() != ""]

        # Check whether the model correctly abstained from unanswerable questions
        refused = [r for r in unanswerable if r["abstained"] == "yes"]

        # Count cases where the model abstained despite having enough information
        wrongly_refused = [r for r in answerable if r["abstained"] == "yes"]

        # Calculate average generation time (excluding initial model loading)
        avg_seconds = sum(float(r["seconds"]) for r in mine) / len(mine)

        print("Model:", model)
        if graded:
            print("  Accuracy:", round(sum(graded) / len(graded), 3), f"({len(graded)}/{len(answerable)} answerable questions graded)")
        else:
            print("  Accuracy: fill the 'score' column first")
        print("  Abstention:", f"{len(refused)}/{len(unanswerable)} unanswerable questions declined")
        print("  Wrongly refused:", f"{len(wrongly_refused)}/{len(answerable)} answerable questions")
        print("  Average time per answer:", round(avg_seconds, 2), "s")
else:
    # Asks every question to every model
    if not os.path.exists(RETRIEVED):
        print("Missing", RETRIEVED, "- run eval_retrieval.py first to save the retrieved chunks.")
        sys.exit(1)

    questions = json.load(open(QUESTIONS, encoding="utf-8"))
    # retrieved.json format: {"1": [{"page": 3, "text": "..."}, ...], "2": [...]}
    retrieved = json.load(open(RETRIEVED, encoding="utf-8"))

    # The assignment asks to always note down the hardware
    print("Hardware:", platform.platform(), "|", platform.processor(), "| CPUs:", os.cpu_count())
    print("Also write down your GPU and RAM in the report.")

    rows = []
    try:
        for model in MODELS:
            # First call loads the model into memory (warm-up), so its time is not measured
            generate([{"role": "user", "content": "Hi"}], model)
            for q in questions:
                # Use the same retrieved chunks for every model to ensure a fair comparison
                chunks = [Chunk(**c) for c in retrieved[str(q["id"])][:TOP_K]]
              
                # Same prompt as the app (backend/prompts.py), so we evaluate the real system
                messages = build_rag_messages(q["question"], chunks)

                # Generate an answer using the same temperature for all models
                raw, seconds = generate(messages, model, TEMPERATURE)
                answer = clean_answer(raw)
                abstained = "yes" if is_abstention(raw) else "no"
                rows.append({
                    "model": model,
                    "id": q["id"],
                    "document": q["document"],
                    "answerable": "yes" if q["answerable"] else "no",
                    "question": q["question"],
                    "expected_answer": q["answer"] or "",
                    "answer": answer,
                    "abstained": abstained,
                    "seconds": round(seconds, 2),
                    "score": "",
                })
                print(model, "| question", q["id"], "|", round(seconds, 2), "s")
    except LLMError as e:
        print(e)
        sys.exit(1)

    # Save all model outputs in a CSV for manual evaluation
    with open(RESULTS, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), delimiter=DELIM)
        writer.writeheader()
        writer.writerows(rows)
    print("Saved", RESULTS, "- now fill the 'score' column by hand and run: python -m eval.eval_llm summary")

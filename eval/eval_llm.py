# eval_llm.py: Experiment 3, which local LLM writes the best answers?
# The search is fixed: every model gets exactly the same chunks for each question
# (the ones eval_retrieval.py saved in eval/data/retrieved.json), so any difference
# comes only from the LLM. The prompt is the same as in the app (backend/prompts.py).
# For every question and model we save:
# - the answer, to grade it by hand: 1 correct, 0.5 partially correct, 0 wrong
# - if the model said "I don't know" (abstention)
# - the seconds it took
# Metrics (assignment, section 4.2):
# - Accuracy: average grade of the answerable questions
# - Abstention: % of unanswerable questions where the model says it doesn't know,
#   and how many answerable questions it wrongly refused
# - Latency: average seconds per answer
#
# Run from the repo root, with Ollama open:
#   python -m eval.eval_llm            asks every question to every model, saves eval/results/results_llm.csv
# #   (then fill the "score" column of the CSV by hand)
#   python -m eval.eval_llm summary    prints the metrics of every model

import csv
import json
import os
import platform
import sys

from backend.llm import LLMError, generate
from backend.prompts import build_rag_messages, clean_answer, is_abstention
from backend.schemas import Chunk

QUESTIONS = "eval/data/questions.json"
RETRIEVED = "eval/data/retrieved.json"
RESULTS = "eval/results/results_llm.csv"

MODELS = ["qwen2.5:3b", "gemma3:4b-it-q4_K_M"]   # change them if your computer can't run them
TOP_K = 5            # chunks given to the LLM (same as the app)
TEMPERATURE = 0.1    # low, so the answers are stable and comparable

COLUMNS = ["model", "id", "document", "answerable", "question", "expected_answer",
           "answer", "abstained", "seconds", "score"]


# Loading
def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def get_chunks(retrieved, question_id):
    # retrieved.json has the chunks as dictionaries, the prompt needs Chunk objects
    chunks = []
    for data in retrieved[str(question_id)][:TOP_K]:
        chunks.append(Chunk(**data))
    return chunks


# Asking
def ask_model(model, questions, retrieved):
    # Asks every question to one model and returns one row per question
    generate([{"role": "user", "content": "Hi"}], model)   # warm-up: loads the model, not timed

    rows = []
    for question in questions:
        chunks = get_chunks(retrieved, question["id"])
        messages = build_rag_messages(question["question"], chunks)   # same prompt as the app
        raw_answer, seconds = generate(messages, model, TEMPERATURE)

        rows.append({
            "model": model,
            "id": question["id"],
            "document": question["document"],
            "answerable": "yes" if question["answerable"] else "no",
            "question": question["question"],
            "expected_answer": question["answer"] or "",
            "answer": clean_answer(raw_answer),
            "abstained": "yes" if is_abstention(raw_answer) else "no",
            "seconds": round(seconds, 2),
            "score": "",   # filled by hand
        })
        print(f"{model} | question {question['id']} | {seconds:.2f} s")
    return rows


def save_rows(rows):
    with open(RESULTS, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, delimiter=";")   # ";" for Excel in Spanish
        writer.writeheader()
        writer.writerows(rows)


# Summary
def read_rows():
    with open(RESULTS, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=";"))


def summarize_model(model, rows):
    # Prints the 3 metrics of one model
    answerable = []
    unanswerable = []
    for row in rows:
        if row["model"] != model:
            continue
        if row["answerable"] == "yes":
            answerable.append(row)
        else:
            unanswerable.append(row)

    # Accuracy: only the answerable questions that are already graded
    # (Excel in Spanish writes 0,5 instead of 0.5)
    scores = []
    for row in answerable:
        if row["score"].strip() != "":
            scores.append(float(row["score"].replace(",", ".")))

    # Abstention: "I don't know" where it should (unanswerable) and where it shouldn't (answerable)
    declined = 0
    for row in unanswerable:
        if row["abstained"] == "yes":
            declined += 1

    wrongly_refused = 0
    for row in answerable:
        if row["abstained"] == "yes":
            wrongly_refused += 1

    # Latency: average of all the answers of this model
    total_seconds = 0
    for row in answerable + unanswerable:
        total_seconds += float(row["seconds"])
    n_answers = len(answerable) + len(unanswerable)

    print("Model:", model)
    if scores:
        print(f"  Accuracy: {sum(scores) / len(scores):.3f} ({len(scores)}/{len(answerable)} answerable questions graded)")
    else:
        print("  Accuracy: fill the 'score' column first")
    if unanswerable:
        print(f"  Abstention: {declined}/{len(unanswerable)} unanswerable questions declined "
              f"({declined / len(unanswerable):.0%})")
    print(f"  Wrongly refused: {wrongly_refused}/{len(answerable)} answerable questions")
    print(f"  Average time per answer: {total_seconds / n_answers:.2f} s")


# Main
if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "summary":
        rows = read_rows()
        models = []
        for row in rows:
            if row["model"] not in models:
                models.append(row["model"])
        for model in models:
            summarize_model(model, rows)
        sys.exit(0)

    if not os.path.exists(RETRIEVED):
        print("Missing", RETRIEVED, "- first run: python -m eval.eval_retrieval save")
        sys.exit(1)

    questions = load_json(QUESTIONS)
    retrieved = load_json(RETRIEVED)

    print("Hardware:", platform.platform(), "|", platform.processor(), "| CPUs:", os.cpu_count())

    rows = []
    for model in MODELS:
        try:
            rows.extend(ask_model(model, questions, retrieved))
        except LLMError as error:
            print(error)
            sys.exit(1)
        save_rows(rows)   # saved after every model, so a crash doesn't lose everything

    print("Saved", RESULTS)
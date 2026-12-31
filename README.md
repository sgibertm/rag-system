# LSDatasheet

LSDatasheet is a web app that runs on your own computer and helps you read datasheets and other technical
documents. You upload a PDF, ask questions about it in English, Spanish, Catalan or French, and it answers
with the **pages the information comes from**. If the answer is not in the document, it tells you so
instead of making something up.

It is built with **Retrieval-Augmented Generation (RAG)** and everything runs **locally**: the embedding
model, the vector database and the LLM. No commercial APIs are used and no data leaves your computer.

Final project of *Deep Learning & Neural Networks* (La Salle, 2026/27).

**Team:** Sandra de Olano, Júlia Escoriza, Sara Gibert

**My contribution (Sara):** LLM integration with Ollama, the Streamlit interface (chat, settings and PDF viewer), testing, and improvements to the embedding step.

---

## How it works

**When you upload a PDF**
1. We extract the text page by page with PyMuPDF and remove repeated headers and footers.
2. We split every page into chunks of 800 characters with 150 characters of overlap. Each chunk keeps its page number, so we can cite it later.
3. Every chunk is converted into an embedding with `intfloat/multilingual-e5-small`.
4. Chunks and embeddings are stored in a local ChromaDB database (`data/chroma/`).
5. The LLM writes a welcome summary of the **whole** document. A long datasheet does not fit in the LLM, so we use map-reduce: we summarize up to 10 groups of pages and then combine them (see `backend/summarizer.py`).

**When you ask a question**
1. We look for the 5 most relevant chunks with **hybrid search**: embeddings (similar meaning) plus BM25 (exact words like `TMR0IF`), combined with Reciprocal Rank Fusion. Optionally, a cross-encoder reorders them (**re-ranking**).
2. The chunks, the question and the last messages of the chat are sent to the local LLM (Gemma 3 4B through Ollama).
3. The answer appears in the chat with its pages, and the PDF viewer next to the chat jumps to the page of the best chunk. You can click any page of an answer to open it in the viewer, or open "See the text used" to read the exact chunks.

---

## Technology stack

| Component | What we use |
|---|---|
| Frontend | Streamlit |
| LLM | `gemma3:4b-it-q4_K_M` (Gemma 3 4B Instruct, Q4_K_M), local with Ollama |
| Embeddings | `intfloat/multilingual-e5-small` (open source, multilingual) |
| Vector database | ChromaDB, stored in `data/chroma/` |
| Keyword search | BM25 (`rank-bm25`) |
| Re-ranking | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (open source, multilingual) |
| PDF text extraction | PyMuPDF |

---

## Installation

You need **Python 3.13** (3.11 or 3.12 should also work), **Ollama** and about **6 GB of free disk space**
for the models. We developed and tested it on macOS (Apple Silicon).

### 1. Get the code
```bash
git clone https://github.com/sgibertm/rag-system.git
cd rag-system
```

### 2. Create a virtual environment
A virtual environment keeps the project's libraries separate from the rest of your computer.

**macOS / Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell)**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

If PowerShell says that running scripts is disabled on this system, allow them only for this
terminal window and activate again:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
```

When it is active, you will see `(.venv)` at the start of the terminal line. You have to activate it again
every time you open a new terminal.

### 3. Install the libraries
```bash
pip install --upgrade pip
pip install -r requirements.txt
```
It can take a few minutes (PyTorch is big).

### 4. Install Ollama and the LLM
Download Ollama from https://ollama.com, install it and open it (on macOS it appears in the menu bar).
Then download the model the app uses (about 3.3 GB):
```bash
ollama pull gemma3:4b-it-q4_K_M
```
To repeat Experiment 3 of the evaluation you also need the second model:
```bash
ollama pull qwen2.5:3b
```
You can check which models you have with `ollama list`.

The embedding and re-ranking models are downloaded automatically from Hugging Face the first time they are
used (a few hundred MB), so the first run needs internet and is slower.

---

## Running the app

With the virtual environment active and Ollama open:
```bash
python -m streamlit run app.py
```
It's important to use `python -m streamlit` instead of only `streamlit`: it makes sure the Streamlit of the virtual
environment is used, and not another one installed on your computer.

The app opens in the browser at http://localhost:8501.

1. Upload a PDF in the sidebar. The app checks that it is a real PDF and that it has text (scanned, image-only PDFs are rejected with a message).
2. Wait for the welcome summary. With a long datasheet (like the 396 pages of the PIC18F4321) it can take 1–2 minutes the first time.
3. Ask your questions in the chat. Each answer shows its pages: click one to see it in the PDF viewer on the right, or click "See the text used" to see the chunks. The arrows of the viewer move through the whole document.

In the sidebar you can change the answer style, the language, the temperature, the search mode, the number
of chunks and turn re-ranking on or off.

---

## Optional features (6 tokens)

| Feature | Tokens | Where |
|---|---|---|
| Interface settings: temperature, answer language (Auto/EN/ES/CA/FR) and answer style (concise, detailed, with examples) | 1 | `frontend/sidebar.py` |
| Conversation memory: the LLM receives the last `MAX_HISTORY = 5` messages, so follow-up questions like "And for Timer1?" work | 1 | `backend/pipeline.py` |
| Hybrid search: embeddings + BM25 combined with Reciprocal Rank Fusion | 2 | `backend/retriever.py` |
| Re-ranking with an open-source cross-encoder (toggle in the sidebar) | 2 | `backend/retriever.py` |

---

## Project structure

```
rag-system/
├── app.py                  # entry point: streamlit run app.py
├── backend/                # the RAG system (works without the interface)
│   ├── config.py           # all the settings in one place
│   ├── pdf_loader.py       # checks the PDF and extracts the text page by page
│   ├── chunking.py         # splits the pages into chunks
│   ├── embeddings.py       # text to vectors
│   ├── vector_store.py     # ChromaDB
│   ├── retriever.py        # vector, BM25 and hybrid search, re-ranking
│   ├── prompts.py          # prompts and "I don't know" detection
│   ├── llm.py              # connection to Ollama
│   ├── summarizer.py       # welcome summary (map-reduce)
│   ├── pipeline.py         # joins everything
│   └── api.py              # the only file the frontend uses
├── frontend/               # Streamlit interface
│   ├── sidebar.py          # left panel: upload and settings
│   ├── chat.py             # header, chat and sources
│   ├── viewer.py           # PDF viewer next to the chat
│   ├── state.py            # what the app remembers between reruns
│   └── styles.py           # CSS
├── eval/                   # evaluation (Part B)
│   ├── eval_retrieval.py   # Experiments 1 and 2
│   ├── eval_llm.py         # Experiment 3
│   ├── eval_search.py      # hybrid search and re-ranking
│   ├── data/               # questions and retrieved chunks (JSON)
│   ├── results/            # results of every experiment (CSV)
│   └── ERROR_ANALYSIS.md   # error analysis
├── assets/                 # logos
├── data/pdfs/              # the 6 training PDFs used in the evaluation
└── .streamlit/config.toml  # theme of the interface
```

All the parameters are in `backend/config.py`. For example, to use 3 chunks instead of 5 change `TOP_K`,
and to use another LLM change `LLM_MODEL` (the model must be downloaded with `ollama pull`).

---

## Evaluation

Our benchmark is `eval/data/questions.json`: 68 questions about the 6 PDFs in `data/pdfs/`, each with the
expected answer and the page where it is (60 answerable and 8 that the documents cannot answer). Our own
10 questions about the ESP32 datasheet are ids 59–68. `eval/data/questions_multilingual.json` has 12 of the
questions translated into Spanish and Catalan.

Run everything from the root of the repository with the virtual environment active:

| Command | What it does | Output |
|---|---|---|
| `python -m eval.eval_retrieval embeddings` | Experiment 1: compares 3 embedding models | `eval/results/results_retrieval.csv` |
| `python -m eval.eval_retrieval embeddings eval/data/questions_multilingual.json` | Experiment 1 with Spanish and Catalan questions | `eval/results/results_retrieval.csv` |
| `python -m eval.eval_retrieval chunking` | Experiment 2: compares 4 chunk sizes | `eval/results/results_retrieval.csv` |
| `python -m eval.eval_retrieval save` | Saves the retrieved chunks for Experiment 3 | `eval/data/retrieved.json` |
| `python -m eval.eval_llm` | Experiment 3: asks every question to 2 LLMs (Ollama must be open) | `eval/results/results_llm.csv` |
| `python -m eval.eval_llm summary` | Accuracy, abstention and latency of each LLM (after grading the `score` column by hand) | printed |
| `python -m eval.eval_search` | Compares vector, BM25 and hybrid search, with and without re-ranking | `eval/results/results_search.csv` |

**Hit@k** = % of answerable questions where at least one of the first k retrieved chunks comes from the right page.

### Results

Hardware: MacBook Air, Apple Silicon (arm64), 8 CPUs, 16 GB of RAM, macOS 26.6.

**Experiment 1: embedding models** (chunks of 800/150, 1,923 chunks)

| Model | Hit@3 (EN) | Hit@5 (EN) | Hit@3 (ES/CA) | Hit@5 (ES/CA) | Indexing time |
|---|---|---|---|---|---|
| all-MiniLM-L6-v2 | 0.817 | 0.850 | 0.583 | 0.667 | 15.9 s |
| bge-small-en-v1.5 | 0.800 | 0.900 | 0.583 | 0.583 | 53.3 s |
| **multilingual-e5-small** | 0.800 | 0.867 | **0.750** | **0.917** | 37.5 s |

With English questions the three models are practically tied, but only e5 keeps working when the question
is in Spanish or Catalan, which is how many students will ask. That is why the app uses e5.

**Experiment 2: chunk size** (multilingual-e5-small)

| Chunk size / overlap | Chunks | Hit@3 | Hit@5 |
|---|---|---|---|
| 400 / 80 | 3,702 | 0.767 | 0.817 |
| **800 / 150** | 1,923 | **0.800** | **0.867** |
| 1000 / 200 | 1,580 | 0.767 | 0.833 |
| 1500 / 300 | 1,102 | 0.700 | 0.767 |

Small chunks cut answers in half and big chunks mix many topics, so 800/150 works best and it is the value
in `backend/config.py`.

**Experiment 3: local LLMs** (same 5 chunks for both models, same prompt as the app, temperature 0.1)

| Model | Accuracy (60 answerable) | Abstention (8 unanswerable) | Wrongly refused | Time per answer |
|---|---|---|---|---|
| qwen2.5:3b | 0.650 | 8/8 | 12/60 | 5.55 s |
| **gemma3:4b-it-q4_K_M** | **0.767** | 7/8 | **0/60** | 8.64 s |

Qwen never invents an answer to an unanswerable question, but it refuses 12 questions that it could answer
(most of them about tables). Gemma answers much better and never refuses by mistake, in exchange for one
invented answer and about 55% more time per answer. The app uses Gemma. The grade and a note for every
answer are in `eval/results/results_llm.csv`.

**Optional features: search modes** (multilingual-e5-small, 800/150)

| Search | Hit@3 | Hit@5 | Time per question |
|---|---|---|---|
| Vector | 0.800 | 0.867 | 15.8 ms |
| BM25 | 0.783 | 0.833 | 1.8 ms |
| **Hybrid (RRF)** | **0.850** | 0.900 | 16.6 ms |
| Vector + re-ranking | 0.850 | **0.917** | 352 ms |
| Hybrid + re-ranking | 0.833 | 0.900 | 338 ms |

Hybrid search finds the right page more often at almost no extra cost, so it is the default. Re-ranking
gives the best Hit@5 on top of vector search, but it does not improve hybrid search and it is about 20 times
slower, so we left it as an option in the sidebar.

### Error analysis
In [`eval/ERROR_ANALYSIS.md`](eval/ERROR_ANALYSIS.md) we look at every failed answer and check whether the
problem was the search or the LLM. The main causes are tables that lose their structure when the text is
extracted, Qwen refusing too often, and some questions whose answer appears on more pages than the one we
labelled. We also explain the prompt change we made after testing the app.


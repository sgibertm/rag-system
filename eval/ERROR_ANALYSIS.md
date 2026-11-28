# Error analysis

For every answer that did not get a full score in Experiment 3, we checked in `eval/data/retrieved.json`
whether one of the 5 chunks given to the LLM came from the right page. This tells us **where** each error
comes from: the search (the LLM never saw the answer) or the LLM (it saw it but answered badly).

## 1. Where the errors come from

Answerable questions with a score below 1 (60 answerable questions per model):

| Error type | qwen2.5:3b | gemma3:4b |
|---|---|---|
| Search miss: the right page is not in the 5 chunks | 6 | 5 |
| Wrong refusal: the page was there, but it said "I don't know" | 10 | 0 |
| Wrong answer: the page was there, but the answer is wrong | 2 | 5 |
| Partial answer: the page was there, but information is missing | 13 | 11 |
| **Total answers below 1** | **31** | **21** |

**Most errors are not search errors.** In about 3 out of 4 failed answers the right page was retrieved, so
the bottleneck is the LLM and the quality of the extracted text, not the embeddings.

Accuracy per document:

| Document | qwen2.5:3b | gemma3:4b | Right page in top 5 |
|---|---|---|---|
| 74LS157 | 0.50 | 0.77 | 11/11 |
| ESP32 | 0.75 | 0.75 | 14/16 |
| MFX Track Protocol | 0.50 | 0.79 | 7/7 |
| Attention is all you need | 0.33 | 0.67 | 6/6 |
| YOLO | 0.65 | 0.75 | 9/10 |
| PIC18F4321 | 0.75 | 0.85 | 5/10 |

## 2. Main causes

### 2.1 Qwen refuses too much
10 of Qwen's 12 wrong refusals happen **with the right page in the context** (questions 4, 7, 9, 10, 11, 24,
25, 26, 27 and 30). Gemma answers all of them. Qwen follows the "say I don't know" rule too strictly when the
text is messy or the answer has to be put together from several sentences. This is the main reason why Gemma
gets 0.767 and Qwen 0.617.

### 2.2 Tables are flattened when the text is extracted
PyMuPDF extracts tables as lines of text, so a value loses its column header. Examples:
- **Q9, Q10, Q11 (74LS157):** supply voltage, supply current and packages are in tables. Qwen refuses; Gemma
  answers, but Q9's answer is a jumble of numbers ("54 74 4.5 4.75 5.0 5.0 5.5 5.25 V").
- **Q18 (ESP32):** both models say `ledc_ls_sig_out0~7` belongs to **I2S** instead of **LED PWM**. Page 49 is
  retrieved, but in the flattened pin table the signal is next to rows of other interfaces. We repeated the
  question in the app, also with re-ranking: page 49 is always found and the answer is still wrong, so
  re-ranking cannot fix it (the problem is inside the chunk).
- **Q31 (Attention paper):** Gemma "reads" Table 3 and invents a list of values that are not in the paper.

**Improvement:** table-aware processing (optional feature 5 of the assignment, which we did not implement):
keep every table row together with its header, e.g. "Interface: LED PWM | Signal: ledc_ls_sig_out0~7".

### 2.3 Other text-extraction artefacts
- **Q3 (74LS157):** the logic equations lose the negation bars (`Ē`, `S̄` become `E`, `S`), so both models
  copy an equation that is wrong as written (0.5 each).
- Symbols such as `×` become `⇥` ("S ⇥ S grid" in Q35).

### 2.4 Search misses: partly a labelling effect
8 answerable questions do not have their reference page in the top 5 (37, 43, 44, 45, 51, 52, 59 and 60).
Five of them are about the PIC18F4321, whose reference page is the feature summary on page 3. The same
information is repeated in the detailed sections (pages 9–10, 55, 105...), and the search finds those pages
instead. Gemma still answered three of these eight questions correctly (43, 45 and 59) from another page.
So **Hit@k is a lower bound**: our questions list only one page, but the answer is often on several.

Real search misses:
- **Q37** "How is the YOLO network trained?": the general wording matches the abstract and the conclusion
  (pages 8 and 2), not the training section (pages 3–4). Both models give a vague answer (0).
- **Q60** "Which Bluetooth specification...?": the chunks talk about Bluetooth in general but not "v4.2".
  Both models score 0.

### 2.5 Partial answers
Most partial answers miss part of a list (Q12 memory, Q14 clock sources, Q35 grid predictions, Q44 power
modes, Q51 A/D features). There's two reasons for that: long lists are split between two chunks of 800 characters, and the
prompt asks for "clear and short" answers, so the model sometimes stops after the first items.

## 3. Abstention ("I don't know")

| | qwen2.5:3b | gemma3:4b |
|---|---|---|
| Unanswerable questions declined | 8/8 | 6/8 |
| Answerable questions wrongly refused | 12/60 | 0/60 |

Gemma's two misses are different:
- **Q55** (YOLO speed on a CPU): Gemma answers with the GPU speed (45 fps on a Titan X). It answers a similar
  question instead of the one asked: a real hallucination.
- **Q58** (Märklin Central Station 3): Gemma writes "The document does not specify...". It is a correct
  refusal, but our detector only accepts the exact sentence at the start of the answer
  (`is_abstention`), so it is counted as a miss. In meaning, Gemma declines 7/8.

Extra observations from testing the app with Gemma (ESP32 datasheet):
- "Does the ESP32 support Wi-Fi 6?" (unanswerable in our benchmark) is answered "No, it supports
  802.11b/g/n". This is a correct inference from the list of supported standards, so "does it support X?"
  questions are borderline as unanswerable questions.
- Off-topic or vague questions ("do you know?", "what is its weather?") get an answer anyway: the model uses
  the irrelevant chunks or repeats its previous answer from the chat history. The prompt only says what to do
  when the answer is not in the context, not when the question is not about the document.

## 4. What we would improve

1. **Table-aware chunking** (Q9, Q10, Q11, Q18, Q31): the biggest source of wrong and refused answers.
2. **More robust abstention:** a prompt rule for questions that are not about the document, and a detector
   that also accepts other wordings ("The document does not specify...").
3. **Reference pages:** list every page where the answer appears, so Hit@k is not underestimated.
4. **More questions:** with 60 answerable questions, each one is worth 1.7 points, so differences of one or
   two questions between configurations are not significant.
5. **Experiment 3 with the app's retrieval:** `retrieved.json` comes from vector search (Experiments 1–2),
   while the app uses hybrid search, which had a better Hit@3 (0.850 vs 0.800). The comparison between the
   two LLMs is fair (same chunks for both), but the app's real accuracy is probably slightly higher.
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
| Wrong answer: the page was there, but the answer is wrong | 1 | 6 |
| Partial answer: the page was there, but information is missing | 11 | 9 |
| **Total answers below 1** | **28** | **20** |

**Most errors are not search errors.** In about 3 out of 4 failed answers the right page was retrieved, so
the bottleneck is the LLM and the quality of the extracted text, not the embeddings.

Accuracy per document:

| Document | qwen2.5:3b | gemma3:4b | Right page in top 5 |
|---|---|---|---|
| 74LS157 | 0.55 | 0.73 | 11/11 |
| ESP32 | 0.75 | 0.75 | 14/16 |
| MFX Track Protocol | 0.57 | 0.93 | 7/7 |
| Attention is all you need | 0.42 | 0.58 | 6/6 |
| YOLO | 0.70 | 0.75 | 9/10 |
| PIC18F4321 | 0.75 | 0.85 | 5/10 |

## 2. Main causes

### 2.1 Qwen refuses too much
10 of Qwen's 12 wrong refusals happen **with the right page in the context** (questions 7, 9, 10, 11, 24,
25, 26, 27, 30 and 38). Gemma answers all of them. Qwen follows the "say I don't know" rule too strictly when
the text is messy or the answer has to be put together from several sentences. This is the main reason why
Gemma gets 0.767 and Qwen 0.650.

### 2.2 Tables are flattened when the text is extracted
PyMuPDF extracts tables as lines of text, so a value loses its column header. Examples:
- **Q9, Q10, Q11 (74LS157):** supply voltage, supply current and packages are in tables. Qwen refuses; Gemma
  answers, but Q9's answer is just the table cells one per line ("54, 74, 4.5, 4.75, 5.0...").
- **Q7 (74LS157):** the difference between Figure 1 and Figure 2 is only in the AC characteristics table.
  Qwen refuses and Gemma mixes up which delay each figure measures.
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
modes, Q51 A/D features). Two reasons: long lists are split between two chunks of 800 characters, and the
prompt asks for "clear and short" answers, so the model sometimes stops after the first items.

## 3. Abstention ("I don't know")

| | qwen2.5:3b | gemma3:4b |
|---|---|---|
| Unanswerable questions declined | 8/8 | 7/8 |
| Answerable questions wrongly refused | 12/60 | 0/60 |

- **Q55** (YOLO speed on a CPU) is Gemma's only miss: it answers with the GPU speed (45 fps on a Titan X).
  It answers a similar question instead of the one asked: a real hallucination.
- Our detector (`is_abstention`) only accepts the exact sentence at the start of the answer. With the first
  version of the prompt, Gemma answered Q58 with "The document does not specify...": a correct refusal that
  was counted as a miss. With the current prompt it uses the exact sentence.
- "Does the ESP32 support Wi-Fi 6?" (unanswerable in our benchmark) was answered "No, it supports
  802.11b/g/n" in one of our app tests. This is a correct inference from the list of supported standards, so
  "does it support X?" questions are borderline as unanswerable questions.

### 3.1 Prompt improvement after testing the app
Testing the app with Gemma, we found that off-topic or vague questions ("do you know?", "what is its
weather?") got an answer anyway: the model used the irrelevant chunks or repeated its previous answer from the
chat history. The prompt only said what to do when the answer is not in the context, not when the question is
not about the document. We added two rules to `SYSTEM_PROMPT` in `backend/prompts.py`:
- Rule 4: if the question is not about the document (greetings, the weather, general knowledge...), reply
  with the "I could not find this information" sentence.
- Rule 6: use the previous messages only to understand the question, and never repeat a previous answer.

We then ran Experiment 3 again with the new prompt (all the results in this document and in
`eval/results/results_llm.csv` are from this second run):

| | Accuracy | Unanswerable declined | Wrongly refused |
|---|---|---|---|
| qwen2.5:3b, first prompt | 0.617 | 8/8 | 12/60 |
| qwen2.5:3b, current prompt | 0.650 | 8/8 | 12/60 |
| gemma3:4b, first prompt | 0.767 | 6/8 | 0/60 |
| gemma3:4b, current prompt | 0.767 | 7/8 | 0/60 |

The new rules did not make the models refuse more answerable questions, and Gemma's abstention improved
from 6/8 to 7/8. Small changes in accuracy (Qwen +0.033, two questions) come from the different wording of
the prompt and are within the noise of 60 questions.

## 4. What we would improve

1. **Table-aware chunking** (Q7, Q9, Q10, Q11, Q18, Q31): the biggest source of wrong and refused answers.
2. **More robust abstention detection:** a detector that also accepts other wordings ("The document does not
   specify..."), and better handling of questions that are similar to the document but not answered by it
   (Q55).
3. **Reference pages:** list every page where the answer appears, so Hit@k is not underestimated.
4. **More questions:** with 60 answerable questions, each one is worth 1.7 points, so differences of one or
   two questions between configurations are not significant.
5. **Experiment 3 with the app's retrieval:** `retrieved.json` comes from vector search (Experiments 1–2),
   while the app uses hybrid search, which had a better Hit@3 (0.850 vs 0.800). The comparison between the
   two LLMs is fair (same chunks for both), but the app's real accuracy is probably slightly higher.
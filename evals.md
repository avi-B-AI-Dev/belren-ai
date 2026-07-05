## Phase 14 (future) — Evaluation harness

Goal: measure answer quality empirically, not by eyeballing. Same build philosophy
as the rest of the project: concept first, one step at a time, confirm before each
code block, test at each step, privacy posture unchanged (eval runs locally, only
chunks transit per query), don't break existing functionality.

**Full plan (5 steps):**

1. Create a fresh project "anthropic_docs" — load 4-5 pages of Anthropic API docs as
   test corpus (.txt/.md). Mix of shapes: Messages API reference (factual/parameter
   lookups), models overview (comparisons), a conceptual page like prompt engineering
   or tool use (multi-part answers spanning chunks), pricing/rate-limits page
   (specific-number lookups + questions docs DON'T cover).

2. Write eval set: ~30 question + known-answer pairs. Deliberately include hard shapes:
   answers spanning two sections, vague follow-ups, and several questions whose answer
   is NOT in the docs (tests whether bot says "I don't know" vs hallucinates). Store as
   JSON or CSV.

3. Write eval script: loop each question through existing retrieval + chat pipeline,
   record per question: question, retrieved chunks, bot answer, known-correct answer.
   Save results to file.

4. Score two things per question:
   (a) retrieval hit — did it retrieve the chunk containing the answer?
   (b) faithfulness/correctness — does answer match known answer AND stay grounded in
       retrieved chunks?
   Start simple (manual or keyword-based scoring), add LLM-as-judge later.

5. Read failures. Group by cause (chunking splitting answers, retrieval threshold too
   strict, bot ignoring sources, etc.), fix the underlying weakness, re-run to confirm
   numbers improve.

**Start point when resumed:** Step 1 only — set up "anthropic_docs" project, get doc
files loaded and indexed. Then stop and confirm before writing eval questions.

**Prerequisite:** core project (through Phase 11) complete and stable.
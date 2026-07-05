# Project Notes

## Improvement Backlog (revisit after Phase 8 ships)

### Query rewriting (Fix 1)
- Noticed during Phase 7 testing — "Can I use the same marinade for both?" failed because retrieval didn't pull both ingredient lists
- Claude correctly reported "documents don't have that info" — actually a retrieval miss, not a Claude failure
- Proposed: insert a Claude call before vector search to rephrase the user's question into a better search query
- Cost: ~2x API cost per question
- Benefit: much better handling of comparison, follow-up, and ambiguous questions
- When: after we have real user data from Phase 8+


## Multi-folder projects (v1.1 or v2)

Currently, each project = one collection from one folder. User asked about supporting multiple folders per project.

**Recommended design:**
- Each project has metadata: name + list of folder paths
- Stored in `projects/<name>.json`:
```json
  {
    "name": "sales-materials",
    "folders": [
      "/Users/avi/Documents/case-studies",
      "/Users/avi/Documents/pitches"
    ],
    "created_at": "...",
    "settings": {...}
  }
```
- Indexing: walk all folders, chunk all docs, store in one collection (metadata tagged with source folder)
- UI: project settings page lets user add/remove folders, reindex
- When file changes detected (Phase 9): only re-process affected folder

**Why we deferred:** v1 only needs one folder per project for the Clayton demo. Multi-folder is a real refactor and would delay the polished demo. Build the foundation now, expand later.


## Phase 9 expansion — folder UI in addition to watching

Originally Phase 9 was just folder-watching (auto-reindex on file changes).
Expanded scope: add UI to create/manage projects from the frontend.

Includes:
- "+ New Project" button in sidebar or header
- Modal: name input, folder path input (text-based; browsers can't open Finder),
  optional description
- Background-task indexing with progress bar
- Backend: `POST /projects`, `DELETE /projects/{name}`, `POST /projects/{name}/reindex`
- Error handling: bad path, no supported files, permission errors
- Active project state managed alongside chats

User wants this — deferred to keep Phase 8F focused on settings and the demo path.


## Project ↔ folder mapping (deferred)

Current model: one project = one folder = one ChromaDB collection. Strict 1:1:1.

Eventually need:
- **One project, multiple folders**: a project could pull from several folders. Project metadata's `source_folder` becomes `source_folders` (list).
- **One folder, multiple projects**: same source folder could be referenced by multiple projects with different settings/scoping.

Implications:
- `source_folder` field → `source_folders` (list)
- Folder watching has to handle a folder shared across projects (deduplicate reindex events)
- Upload-to-project needs to ask which folder when there's more than one
- UI: project settings page with "Add folder" / "Remove folder" actions

Stay with 1:1:1 through Phase 9. Tackle multi-folder as a v1.1 refactor once core flows work.


## File format support

Currently supported: .txt, .md, .pdf, .docx, .pptx, .xlsx

**Quality notes:**
- .txt, .md, .pdf, .docx, .pptx: work well — prose-heavy, chunks cleanly
- .xlsx: works for sheets with text content (descriptions, notes). 
  Weaker for pure numeric tables or large transaction logs.
  For those use cases, RAG isn't the right tool — query a database instead.

**Future format support to consider:**
- .csv: text-based, easy to add. Similar caveats as .xlsx.
- .html: easy with BeautifulSoup. Useful if Clayton wants to ingest internal web pages.
- Scanned PDFs (OCR): hard. Requires Tesseract + pytesseract. Variable quality.
- Images/screenshots: requires multimodal model (Claude can see images natively).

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

## Display name vs. slug for projects (deferred)

User wants to create projects with spaces/capitals in the name (e.g. "Anthropic Docs").
Currently blocked: name is used as folder name + ChromaDB collection name + URL path,
none of which handle spaces cleanly.

**Proper solution (Option 3):**
- Add `display_name` field to project metadata (what user types/sees: "Anthropic Docs")
- Keep `name` as an auto-generated slug (internal: "anthropic-docs") for folder/collection/URL
- Slug generation: lowercase, spaces→dashes, strip special chars, dedupe collisions
- Frontend shows display_name everywhere; sends name (slug) for all operations
- Backfill display_name for existing projects (default = name)

**Effort:** ~30-40 min, touches projects.py, server.py create endpoint, App.jsx
sidebar rendering + create modal.

**Deferred:** do after eval harness + remaining 9.x. Not blocking. Workaround = use
dashes (anthropic-docs).
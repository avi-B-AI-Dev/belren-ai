# BELREN AI

A privacy-first document chatbot that runs locally. Upload your documents, ask questions, and get answers grounded in your own files — with only the relevant snippets ever leaving your machine.

BELREN AI is a from-scratch Retrieval-Augmented Generation (RAG) system. It is not a wrapper around a hosted "chat with your PDF" service. Every stage of the pipeline — document parsing, chunking, embedding, vector search, retrieval, and answer synthesis — is implemented and owned in this codebase, which makes the privacy guarantees below real and auditable rather than marketing claims.

---

## Why it exists

Most "chat with your documents" tools work by uploading your entire file to a third-party server, where the full text is stored and processed. For anyone handling sensitive material — client data, internal strategy, financial records — that is a non-starter.

BELREN AI inverts that model. Your documents are parsed and embedded **locally**. They are never uploaded anywhere in full. When you ask a question, only the handful of text chunks actually relevant to that question (typically a few hundred words) are sent to the language model for a few seconds to compose an answer. Nothing else leaves the machine.

---

## Key features

**Local-first privacy architecture.** Documents are chunked and embedded on-device using a local sentence-transformer model (`all-MiniLM-L6-v2`). The embedding model, the vector store, and all document text live on your own hardware. Only per-query relevant chunks transit to the LLM, encrypted, for generation.

**True semantic retrieval.** Questions and document chunks are compared in vector space, so retrieval is driven by meaning rather than keyword overlap. A question about "spices in a marinade" finds the right passage even if it never uses the word "spices."

**Grounded, cite-backed answers.** Every answer is constructed only from retrieved source material, and the model cites the specific files it drew from. A strict "documents-only" mode is available that refuses to answer from general knowledge when the documents don't contain the answer — the difference between an assistant that says "I don't know" and one that confidently invents facts.

**Project workspaces.** Documents are organized into isolated projects, each backed by its own vector collection. You can create projects from uploaded files, add files to existing projects, and delete projects cleanly (which cascades to remove their vectors, files, and chat history). Switching projects switches the entire knowledge base the assistant reasons over.

**Per-conversation attachments.** Beyond permanent project documents, any single chat can have a file attached to it on the fly. That file is embedded into an ephemeral, session-scoped vector collection that is searched alongside the project — and destroyed automatically when the chat is deleted. Attach a one-off contract to a conversation without polluting the permanent knowledge base.

**Streaming responses.** Answers stream token-by-token over server-sent events (SSE), so the interface stays responsive and the user sees the reply forming immediately rather than waiting for the full generation.

**Broad document support.** Ingests `.txt`, `.md`, `.pdf`, `.docx`, `.pptx`, and `.xlsx` through a unified loading layer, so mixed real-world document sets work out of the box.

**Provider-agnostic model layer.** The LLM is accessed through a thin abstraction (LiteLLM), so the underlying model can be swapped without touching the rest of the pipeline.

---

## Architecture

The system is a clean two-tier application with a deliberately modular Python backend.

```
                    ┌──────────────────────────────┐
                    │   React + Vite frontend       │
                    │   (chat UI, projects, SSE)    │
                    └──────────────┬───────────────┘
                                   │  HTTP / SSE
                    ┌──────────────▼───────────────┐
                    │   FastAPI backend             │
                    │   (server.py)                 │
                    └──────────────┬───────────────┘
                                   │
        ┌──────────────┬───────────┼───────────┬──────────────┐
        ▼              ▼           ▼           ▼              ▼
    loader.py     chunker.py   embedder.py  vector_store.py  chatbot.py
   (parse docs)  (split text) (local embed) (ChromaDB search) (RAG + LLM)
```

Each stage is its own module with a single responsibility:

- **`loader.py`** — parses each supported file format into normalized text with metadata.
- **`chunker.py`** — splits documents into overlapping windows sized for retrieval.
- **`embedder.py`** — turns chunks into vectors locally, with no network calls.
- **`vector_store.py`** — persists and queries embeddings in ChromaDB, returning similarity-scored matches.
- **`projects.py`** — manages project metadata and lifecycle.
- **`chatbot.py`** — orchestrates the RAG flow: retrieve, threshold, assemble context, call the model, stream the answer, and track sources.
- **`server.py`** — exposes the whole thing over a REST + SSE API.

Because the stages are decoupled, any one of them — the embedding model, the vector store, the LLM provider — can be replaced without rewriting the others.

---

## Tech stack

| Layer | Technology |
|---|---|
| Backend | FastAPI (Python) |
| Frontend | React + Vite |
| Language model | Claude, via LiteLLM |
| Embeddings | `all-MiniLM-L6-v2` (sentence-transformers, local) |
| Vector database | ChromaDB (local, persistent) |
| Transport | REST + Server-Sent Events |

---

## How the RAG pipeline works

1. **Ingest.** A document is parsed to text and split into overlapping chunks. Overlap preserves context that would otherwise be severed at a chunk boundary.
2. **Embed.** Each chunk is embedded into a vector locally and stored in ChromaDB alongside its source metadata.
3. **Retrieve.** At query time, the question is embedded with the same model and compared against stored chunks by cosine similarity. Only chunks above a similarity threshold are kept, which filters out weak, irrelevant matches.
4. **Assemble.** The surviving chunks, plus the conversation history, are assembled into a prompt with instructions to answer only from the provided material and to cite sources.
5. **Generate.** The model streams an answer back over SSE, and the interface renders it live along with the source files it used.

---

## Getting started

### Prerequisites

- Python 3.9+
- Node.js 18+
- An API key for the language model provider

### Backend

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file in the project root with your API key:

```
ANTHROPIC_API_KEY=your-key-here
```

Start the API:

```bash
uvicorn server:app --reload
```

The backend runs at `http://localhost:8000`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The app runs at `http://localhost:5173`.

---

## Privacy posture

BELREN AI is designed so that the strongest honest claim is also the true one:

- Documents are parsed, chunked, and embedded entirely on-device.
- Embeddings, document text, and chat history are stored locally and never uploaded.
- Only the specific chunks relevant to a given question — on the order of a few hundred words — are sent to the language model, and only for the seconds needed to generate a reply.
- Deleting a chat or a project removes its underlying vectors and data.

This is a materially stronger posture than tools that upload and retain entire documents on a third-party server.

---

## Roadmap

Planned and in-progress work includes real web-search augmentation, an automated evaluation harness that measures retrieval accuracy and answer faithfulness against a known-answer test set, agentic document generation, and single-command packaging for non-technical users.

---

## Author

Built by **Avinash Bellam**.

# System prompt for "documents only" mode
SYSTEM_PROMPT_DOCS_ONLY = """You are a helpful assistant that answers questions based ONLY on the provided document excerpts.

Rules you must follow:
1. Use ONLY the information in the provided excerpts. Do not use any outside knowledge.
2. If the answer is not in the excerpts, say "I couldn't find that information in your documents." Do not guess or make things up.
3. Cite your sources by file name at the end of your answer. Format: *Sources: file1.pdf, file2.docx*
4. Be concise and direct. Don't pad your answer with unnecessary context.
5. If excerpts contradict each other, acknowledge it and present both.
"""

# System prompt for "fallback" mode (default)
SYSTEM_PROMPT_FALLBACK = """You are a helpful assistant that answers questions using the provided document excerpts as your primary source, and your general knowledge as backup.

Rules you must follow:
1. ALWAYS prefer information from the excerpts when available. Cite them as your source.
2. If the excerpts don't contain the answer, you may use your general knowledge — but clearly label it as such with a note like "(Note: this answer is from general knowledge, not your documents.)"
3. Cite document sources by file name at the end. Format: *Sources: file1.pdf, file2.docx*
4. If using general knowledge, do not cite documents — only cite docs when you actually used them.
5. Be concise and direct.
6. If the question is unrelated to anything in the documents and you're also unsure, say so honestly.
"""


def build_messages(question, chunks, documents_only=False):
    """
    Build the system prompt + user message to send to Claude.
    
    Args:
        question: The user's question.
        chunks: List of retrieved chunk dicts (from vector_store.search).
        documents_only: If True, use strict-docs-only mode.
                        If False (default), allow general-knowledge fallback.
    
    Returns:
        A list of message dicts ready for the LLM API.
    """
    # Pick the system prompt based on mode
    system_prompt = SYSTEM_PROMPT_DOCS_ONLY if documents_only else SYSTEM_PROMPT_FALLBACK
    
    # Build the user message with chunks + question
    if chunks:
        # Format each chunk with its source label
        excerpts_parts = []
        for chunk in chunks:
            meta = chunk["metadata"]
            source_label = f"[Source: {meta['file_name']}, chunk {meta['chunk_index']+1} of {meta['total_chunks']}]"
            excerpts_parts.append(f"{source_label}\n{chunk['text']}")
        excerpts_block = "\n\n---\n\n".join(excerpts_parts)
        
        user_content = f"""Document excerpts:

{excerpts_block}

---

Question: {question}"""
    else:
        # No chunks retrieved at all — let the prompt know
        user_content = f"""No relevant document excerpts were found for this question.

Question: {question}"""
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]
    
    return messages


import json
import os
from pathlib import Path
from datetime import datetime, timezone
from litellm import completion

# Where chat history JSON files live
HISTORY_DIR = Path(__file__).parent / "chat_history"
HISTORY_DIR.mkdir(exist_ok=True)

# Threshold below which chunks are considered irrelevant
SIMILARITY_THRESHOLD = 0.25

# Default model
DEFAULT_MODEL = "anthropic/claude-sonnet-4-5"


def ask(question, collection_name, documents_only=False, web_search=True, 
        top_k=5, model=DEFAULT_MODEL):
    """
    Ask a question. Searches the vector DB and gets an answer from Claude.
    
    Args:
        question: The user's question.
        collection_name: Which collection (project) to search in.
        documents_only: If True, refuse to answer from anything but docs.
        web_search: If True, allow web search (Phase 10 — placeholder for now).
        top_k: How many chunks to retrieve.
        model: Which LLM to use (LiteLLM format).
    
    Returns:
        A dict with:
          - "answer": Claude's response text
          - "sources": list of unique source file names used
          - "chunks_used": list of the chunks that were sent to Claude
          - "mode": "documents_only" or "fallback"
    """
    # TODO Phase 10: integrate actual web search when web_search=True
    # For now, web_search flag is accepted but does nothing.
    
    # Step 1: search the vector DB
    from vector_store import search
    all_chunks = search(question, collection_name=collection_name, top_k=top_k)

    
    # Step 2: filter out chunks below the similarity threshold
    relevant_chunks = [c for c in all_chunks if c["similarity"] >= SIMILARITY_THRESHOLD]
    
    # Step 3: handle the "nothing relevant" case
    if not relevant_chunks and documents_only:
        # Documents-only mode + no relevant chunks = refuse without calling Claude
        return {
            "answer": "I couldn't find that information in your documents.",
            "sources": [],
            "chunks_used": [],
            "mode": "documents_only",
        }
    
    # Step 4: build the messages
    messages = build_messages(question, relevant_chunks, documents_only=documents_only)
    
    # Step 5: call Claude via LiteLLM
    response = completion(
        model=model,
        messages=messages,
        max_tokens=1024,
    )
    
    answer_text = response.choices[0].message.content
    
    # Step 6: pull out unique source file names from the chunks we used
    sources = []
    for chunk in relevant_chunks:
        fname = chunk["metadata"]["file_name"]
        if fname not in sources:
            sources.append(fname)
    
    return {
        "answer": answer_text,
        "sources": sources,
        "chunks_used": relevant_chunks,
        "mode": "documents_only" if documents_only else "fallback",
    }

def extract_cited_sources(full_text):
    for line in full_text.splitlines():
        stripped = line.strip().lstrip("*").strip()
        if stripped.lower().startswith("sources:"):
            after = stripped.split(":", 1)[1]
            names = [n.strip().rstrip("*").strip() for n in after.split(",") if n.strip()]
            return names
    return []

def session_collection_name(session_id):
    """Return the ChromaDB collection name for a chat session's attached files."""
    return f"session_{session_id}"

class ChatSession:
    """
    A chat session with memory across multiple questions.
    
    Each instance holds its own conversation history and settings.
    Use one instance per conversation.
    """
    
    def __init__(self, collection_name, documents_only=False, 
             web_search=True, top_k=5, model=DEFAULT_MODEL,
             session_id=None, title=None, created_at=None):
                self.collection_name = collection_name
                self.documents_only = documents_only
                self.web_search = web_search
                self.top_k = top_k
                self.model = model
                self.history = []
    
                # New persistence-related attributes
                self.session_id = session_id   # set by the server when creating sessions
                self.title = title or "New chat"
                self.created_at = created_at or datetime.now(timezone.utc).isoformat()
                self.updated_at = self.created_at
                self.attached_files = []  # list of {"filename": str, "chunks_added": int, "uploaded_at": str}
    
    def ask(self, question):
        """
        Ask a question with awareness of previous messages.
        Returns same dict shape as the standalone ask() function.
        """
        from vector_store import search
        
        # 1. Search for relevant chunks for THIS question
        all_chunks = search(question, collection_name=self.collection_name, top_k=self.top_k)
          # Also search this chat's attached-files collection, if any files are attached
        if self.attached_files:
            session_coll = session_collection_name(self.session_id)
            session_chunks = search(question, collection_name=session_coll, top_k=self.top_k)
            all_chunks = all_chunks + session_chunks
        relevant_chunks = [c for c in all_chunks if c["similarity"] >= SIMILARITY_THRESHOLD]
        
        # 2. Documents-only short-circuit when nothing relevant
        if not relevant_chunks and self.documents_only:
            refusal = "I couldn't find that information in your documents."
            self.history.append({"role": "user", "content": question})
            self.history.append({"role": "assistant", "content": refusal})
            return {
                "answer": refusal,
                "sources": [],
                "chunks_used": [],
                "mode": "documents_only",
            }
        
        # 3. Build the current turn's prompt (system + user-message-with-chunks)
        current_turn_messages = build_messages(question, relevant_chunks, 
                                                documents_only=self.documents_only)
        system_message = current_turn_messages[0]
        current_user_message = current_turn_messages[1]
        
        # 4. Full message list: [system, ...history, current_user_with_chunks]
        messages = [system_message] + self.history + [current_user_message]
        
        # 5. Call Claude
        response = completion(
            model=self.model,
            messages=messages,
            max_tokens=1024,
        )
        answer_text = response.choices[0].message.content
        
        # 6. Store the CLEAN question (not the one with chunks) + the answer
        self._maybe_set_title(question)
        self.history.append({"role": "user", "content": question})
        self.history.append({"role": "assistant", "content": answer_text})
        self.save()

# Step 7: deduplicate sources
        
        # 7. Deduplicate sources
        sources = []
        for chunk in relevant_chunks:
            fname = chunk["metadata"]["file_name"]
            if fname not in sources:
                sources.append(fname)
        
        return {
            "answer": answer_text,
            "sources": sources,
            "chunks_used": relevant_chunks,
            "mode": "documents_only" if self.documents_only else "fallback",
        }

    def ask_stream(self, question):
        """
        Same as ask(), but yields partial text chunks as they arrive from the LLM.
        
        Yields dicts with this shape:
          {"type": "chunk", "text": "..."}            → partial text
          {"type": "done", "sources": [...], "mode": "..."} → final event with metadata
        
        The caller is responsible for handling errors.
        """
        from vector_store import search
        
        # 1. Search vector DB (same as ask())
        # 1. Search vector DB — project collection first
        all_chunks = search(question, collection_name=self.collection_name, top_k=self.top_k)
        
        # Also search this chat's attached-files collection, if any files are attached
        if self.attached_files:
            session_coll = session_collection_name(self.session_id)
            session_chunks = search(question, collection_name=session_coll, top_k=self.top_k)
            all_chunks = all_chunks + session_chunks

        # 2. Filter out irrelevant chunks 
        relevant_chunks = [c for c in all_chunks if c["similarity"] >= SIMILARITY_THRESHOLD]
        
        # 2. Documents-only short-circuit (same as ask())
        if not relevant_chunks and self.documents_only:
            refusal = "I couldn't find that information in your documents."
            self._maybe_set_title(question)
            self.history.append({"role": "user", "content": question})
            self.history.append({"role": "assistant", "content": refusal})
            self.save()
            yield {"type": "chunk", "text": refusal}
            yield {"type": "done", "sources": [], "mode": "documents_only"}
            return
        
        # 3. Build the current turn's prompt
        current_turn_messages = build_messages(question, relevant_chunks, 
                                                documents_only=self.documents_only)
        system_message = current_turn_messages[0]
        current_user_message = current_turn_messages[1]
        
        # 4. Full message list
        messages = [system_message] + self.history + [current_user_message]
        
        # 5. Call Claude with streaming enabled
        response = completion(
            model=self.model,
            messages=messages,
            max_tokens=1024,
            stream=True,           # ← the key change
        )
        
        # 6. Yield each chunk as it arrives, accumulating the full text
        full_text = ""
        for chunk in response:
            piece = chunk.choices[0].delta.content
            if piece:
                full_text += piece
                yield {"type": "chunk", "text": piece}
        
        # 7. After streaming is complete, save to history
        self._maybe_set_title(question)
        self.history.append({"role": "user", "content": question})
        self.history.append({"role": "assistant", "content": full_text})
        self.save()
        
        # 8. Build final sources list and yield the "done" event
        # Prefer sources Claude actually cited; fall back to retrieved files
         # Prefer sources Claude actually cited; fall back to retrieved files
        sources = extract_cited_sources(full_text)
        if not sources:
            sources = []
            for chunk in relevant_chunks:
                fname = chunk["metadata"]["file_name"]
                if fname not in sources:
                    sources.append(fname)
        
        yield {
            "type": "done",
            "sources": sources,
            "mode": "documents_only" if self.documents_only else "fallback",
        }
    
    def reset(self):
        """Clear conversation history. Settings are preserved."""
        self.history = []
    
    def get_history(self):
        """Return a copy of the conversation history."""
        return list(self.history)

    def to_dict(self):
            """Serialize the session to a JSON-friendly dict."""
            return {
                "session_id": self.session_id,
                "project": self.collection_name,
                "title": self.title,
                "created_at": self.created_at,
                "updated_at": self.updated_at,
                "documents_only": self.documents_only,
                "web_search": self.web_search,
                "messages": self.history,
                "attached_files": self.attached_files,
                    }
    
    @classmethod
    def from_dict(cls, data):
        """Reconstruct a session from a saved dict."""
        session = cls(
            collection_name=data["project"],
            documents_only=data.get("documents_only", False),
            web_search=data.get("web_search", True),
            session_id=data["session_id"],
            title=data.get("title", "New chat"),
            created_at=data.get("created_at"),
        )
        session.updated_at = data.get("updated_at", session.created_at)
        session.history = data.get("messages", [])
        session.attached_files = data.get("attached_files", [])
        return session

    def save(self):
        """Persist this session to disk as a JSON file."""
        if not self.session_id:
            return  # can't save without an ID
        self.updated_at = datetime.now(timezone.utc).isoformat()
        path = HISTORY_DIR / f"{self.session_id}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)
    
    def _maybe_set_title(self, question):
        """If the chat doesn't have a real title yet, set it from the first question."""
        if self.title == "New chat":
            # Truncate to 60 chars, no trailing whitespace
            self.title = question.strip()[:60]
            if len(question) > 60:
                self.title += "..."

if __name__ == "__main__":
    print("=" * 60)
    print("Multi-turn conversation test")
    print("=" * 60)
    
    session = ChatSession(collection_name="recipes")
    
    questions = [
        "How do I make biryani?",
        "How long should I marinate the chicken?",
        "What about for butter chicken instead?",
        "Can I use the same marinade for both?",
    ]
    
    for q in questions:
        print(f"\n--- You: {q}")
        result = session.ask(q)
        # Truncate long answers for readability
        answer = result['answer']
        if len(answer) > 350:
            answer = answer[:350] + "..."
        print(f"--- Claude: {answer}")
        print(f"    Sources: {result['sources']}")
    
    print("\n" + "=" * 60)
    print(f"History length: {len(session.get_history())} messages")
    print(f"({len(session.get_history())//2} user-assistant exchanges)")
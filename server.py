from fastapi import FastAPI, HTTPException, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional, List
import uuid
import json
import shutil

from vector_store import get_client
from chatbot import ChatSession

app = FastAPI(title="Custom AI Chat", version="0.1.0")

# Allow the React frontend (and any local dev tool) to call this server.
# For production, restrict allow_origins to specific domains.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load existing chats from disk on startup
def load_existing_sessions():
    """Scan the chat_history folder and load all sessions into memory."""
    from chatbot import HISTORY_DIR, ChatSession
    import json
    
    if not HISTORY_DIR.exists():
        return
    
    for file_path in HISTORY_DIR.glob("*.json"):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            session = ChatSession.from_dict(data)
            sessions[session.session_id] = session
        except Exception as e:
            print(f"⚠️  Failed to load {file_path.name}: {e}")

# Note: actually call it after sessions dict exists below

# In-memory session store. Maps session_id → ChatSession instance.
# Lost on server restart — that's OK for v1; we'll persist to disk later.
sessions = {}
load_existing_sessions()


# ─────────────────────────────────────────────────────────────
# Request / response schemas
# ─────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    project: str
    question: str
    session_id: Optional[str] = None
    documents_only: bool = False
    web_search: bool = True


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    sources: list
    mode: str


# ─────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────

@app.get("/")
def health_check():
    """Simple health check to confirm the server is running."""
    return {"status": "ok", "service": "Custom AI Chat"}


@app.get("/projects")
def list_projects():
    """List all projects (collections) in the vector database."""
    client = get_client()
    collections = client.list_collections()
    
    projects = []
    for col in collections:
        if col.name.startswith("session_"):
            continue
        projects.append({
            "name": col.name,
            "chunk_count": col.count(),
        })
    
    return {"projects": projects}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    """
    Send a question. Returns the answer with sources.
    If session_id is omitted, a new session is created and its id is returned.
    """
    # Use the supplied session id, or mint a new one
    session_id = request.session_id or str(uuid.uuid4())
    
    # Get or create the session
    if session_id not in sessions:
        sessions[session_id] = ChatSession(
            collection_name=request.project,
            documents_only=request.documents_only,
            web_search=request.web_search,
        )
    
    sessions[session_id].session_id = session_id
    session = sessions[session_id]
    
    # Allow toggles to be updated per-message (the user might flip them mid-chat)
    session.documents_only = request.documents_only
    session.web_search = request.web_search
    
    # Run the chat
    try:
        result = session.ask(request.question)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chat failed: {str(e)}")
    
    return ChatResponse(
        session_id=session_id,
        answer=result["answer"],
        sources=result["sources"],
        mode=result["mode"],
    )


@app.post("/chat/stream")
def chat_stream(request: ChatRequest):
    """
    Streaming version of /chat. Returns Server-Sent Events.
    
    Each event is formatted as:
      data: {"type": "chunk", "text": "..."}
      data: {"type": "done", "sources": [...], "mode": "..."}
      data: {"type": "session_id", "session_id": "..."}
    """
    # Same setup as /chat
    session_id = request.session_id or str(uuid.uuid4())
    
    if session_id not in sessions:
        sessions[session_id] = ChatSession(
            collection_name=request.project,
            documents_only=request.documents_only,
            web_search=request.web_search,
        )
    
    session = sessions[session_id]
    session.documents_only = request.documents_only
    session.web_search = request.web_search
    
    def event_generator():
        """Generator that yields SSE-formatted events."""
        # First event: send the session_id so the frontend can save it
        yield f"data: {json.dumps({'type': 'session_id', 'session_id': session_id})}\n\n"
        
        try:
            # Stream the actual response
            for event in session.ask_stream(request.question):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            # If something goes wrong, send an error event
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",   # disable nginx buffering if behind one
        },
    )

@app.get("/chats")
def list_chats():
    """
    List all saved chats, newest first.
    Returns title, id, project, and timestamps for each.
    """
    chat_list = []
    for sid, session in sessions.items():
        chat_list.append({
            "session_id": sid,
            "title": session.title,
            "project": session.collection_name,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
            "message_count": len(session.history),
        })
    # Newest first (by updated_at)
    chat_list.sort(key=lambda c: c["updated_at"], reverse=True)
    return {"chats": chat_list}


@app.get("/chats/{session_id}")
def get_chat(session_id: str):
    """
    Load full details of one chat, including all messages.
    """
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    session = sessions[session_id]
    return {
        "session_id": session_id,
        "title": session.title,
        "project": session.collection_name,
        "created_at": session.created_at,
        "updated_at": session.updated_at,
        "documents_only": session.documents_only,
        "web_search": session.web_search,
        "messages": session.history,
    }


@app.delete("/chats/{session_id}")
def delete_chat(session_id: str):
    """
    Delete a chat permanently (from memory and disk).
    """
    from chatbot import HISTORY_DIR
    from chatbot import session_collection_name
    
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    # Remove from memory
    del sessions[session_id]
    
    # Remove the filegrep -n "delete" vector_store.py
    file_path = HISTORY_DIR / f"{session_id}.json"
    if file_path.exists():
        file_path.unlink()

        # Drop this chat's attached-files collection, if it exists
    try:
        client = get_client()
        client.delete_collection(session_collection_name(session_id))
    except Exception:
        pass
    
    return {"status": "deleted", "session_id": session_id}

@app.post("/projects")
async def create_project_endpoint(
    name: str = Form(...),
    description: str = Form(""),
    files: List[UploadFile] = File(default=[]),
):
    """
    Create a new project from uploaded files.
    
    Accepts multipart/form-data:
      - name: project name (letters, numbers, dashes, underscores only)
      - description: optional description
      - files: one or more files (.txt, .md, .pdf, .docx)
    
    Files are saved to projects/<name>/ and indexed into a ChromaDB collection.
    """
    from pathlib import Path
    from projects import (
        create_project as create_project_metadata,
        get_project,
        PROJECTS_DIR,
    )
    from loader import load_folder
    from chunker import chunk_documents
    from embedder import embed_chunks
    from vector_store import index_chunks
    
    # --- Validate name ---
    name = name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Project name is required")
    
    forbidden_chars = set(' /\\:*?"<>|')
    if any(c in forbidden_chars for c in name):
        raise HTTPException(
            status_code=400,
            detail="Project name cannot contain spaces or special characters. Use letters, numbers, dashes, or underscores."
        )
    
    if get_project(name) is not None:
        raise HTTPException(status_code=409, detail=f"A project named '{name}' already exists")
    
    # --- Validate files ---
    
    
    SUPPORTED_EXTENSIONS = {'.txt', '.md', '.pdf', '.docx', '.pptx', '.xlsx'}
    MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB
    
    for f in files:
        ext = Path(f.filename).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type: {f.filename}. Supported: .txt, .md, .pdf, .docx, .pptx, .xlsx"
            )
    
    # --- Save files to project folder ---
    project_folder = PROJECTS_DIR / name
    project_folder.mkdir(parents=True, exist_ok=False)
    
    try:
        for f in files:
            target_path = project_folder / f.filename
            
            # Handle filename conflicts within this batch
            counter = 2
            while target_path.exists():
                stem = Path(f.filename).stem
                ext = Path(f.filename).suffix
                target_path = project_folder / f"{stem} ({counter}){ext}"
                counter += 1
            
            content = await f.read()
            if len(content) > MAX_FILE_SIZE:
                raise HTTPException(
                    status_code=400,
                    detail=f"File too large: {f.filename} (max 50MB)"
                )
            
            with open(target_path, "wb") as out:
                out.write(content)
    except Exception as e:
        shutil.rmtree(project_folder, ignore_errors=True)
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"Failed to save files: {str(e)}")
    
    # --- Index the project folder ---
    try:
        docs = load_folder(str(project_folder))
    
        if docs:
            chunks = chunk_documents(docs, chunk_size=300, overlap=30)
            chunks = embed_chunks(chunks)
            chunk_count = index_chunks(chunks, collection_name=name)
        else:
            # Empty project — still create an empty ChromaDB collection so it shows in /projects
            from vector_store import get_or_create_collection
            get_or_create_collection(name)
            chunk_count = 0
    except Exception as e:
        shutil.rmtree(project_folder, ignore_errors=True)
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"Indexing failed: {str(e)}")
    
    # --- Create metadata ---
    metadata = create_project_metadata(
        name=name,
        source_folder=str(project_folder),
        description=description.strip(),
    )
    
    return {
        "status": "created",
        "project": metadata,
        "documents_loaded": len(docs),
        "chunks_indexed": chunk_count,
    }

@app.delete("/projects/{name}")
def delete_project_endpoint(name: str):
    """
    Delete a project and everything associated with it:
      - ChromaDB collection
      - Project content folder
      - Project metadata file
      - All chats belonging to this project
    """
    from projects import get_project, delete_project_metadata, PROJECTS_DIR
    from chatbot import HISTORY_DIR
    
    # Check project exists
    metadata = get_project(name)
    if metadata is None:
        raise HTTPException(status_code=404, detail=f"Project '{name}' not found")
    
    # 1. Delete the ChromaDB collection
    try:
        client = get_client()
        client.delete_collection(name)
    except Exception as e:
        # Collection may not exist for empty projects; log but proceed
        print(f"Note: could not delete collection {name}: {e}")
    
    # 2. Delete the project content folder
    project_folder = PROJECTS_DIR / name
    if project_folder.exists():
        shutil.rmtree(project_folder)
    
    # 3. Delete the metadata file
    delete_project_metadata(name)
    
    # 4. Delete all chats belonging to this project (in memory and on disk)
    chats_to_delete = [
        sid for sid, session in sessions.items()
        if session.collection_name == name
    ]
    deleted_chat_count = 0
    for sid in chats_to_delete:
        del sessions[sid]
        chat_file = HISTORY_DIR / f"{sid}.json"
        if chat_file.exists():
            chat_file.unlink()
            deleted_chat_count += 1
    
    return {
        "status": "deleted",
        "project": name,
        "chats_deleted": deleted_chat_count,
    }

@app.post("/projects/{name}/upload")
async def upload_to_project(
    name: str,
    files: List[UploadFile] = File(...),
):
    """
    Upload one or more files to an existing project.
    
    Files are saved to projects/<name>/ (renaming on conflict) and indexed.
    """
    from pathlib import Path
    from projects import get_project, update_project
    from loader import load_document
    from chunker import chunk_documents
    from embedder import embed_chunks
    from vector_store import index_chunks
    
    # --- Validate project exists ---
    metadata = get_project(name)
    if metadata is None:
        raise HTTPException(status_code=404, detail=f"Project '{name}' not found")
    
    if not files:
        raise HTTPException(status_code=400, detail="At least one file is required")
    
    # --- Validate file types ---
    SUPPORTED_EXTENSIONS = {'.txt', '.md', '.pdf', '.docx', '.pptx', '.xlsx'}
    MAX_FILE_SIZE = 50 * 1024 * 1024
    
    for f in files:
        ext = Path(f.filename).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type: {f.filename}. Supported: .txt, .md, .pdf, .docx, .pptx, .xlsx"
            )
    
    project_folder = Path(metadata["source_folder"])
    if not project_folder.exists():
        # Edge case — folder got deleted externally. Recreate it.
        project_folder.mkdir(parents=True, exist_ok=True)
    
    # --- Save files with conflict handling ---
    saved_paths = []
    saved_renames = []  # track which files got renamed
    
    try:
        for f in files:
            original_name = f.filename
            target_path = project_folder / original_name
            
            # If a file with this name already exists, rename to "(2)", "(3)", etc.
            counter = 2
            while target_path.exists():
                stem = Path(original_name).stem
                ext = Path(original_name).suffix
                new_name = f"{stem} ({counter}){ext}"
                target_path = project_folder / new_name
                counter += 1
            
            if target_path.name != original_name:
                saved_renames.append({"original": original_name, "saved_as": target_path.name})
            
            content = await f.read()
            if len(content) > MAX_FILE_SIZE:
                raise HTTPException(
                    status_code=400,
                    detail=f"File too large: {original_name} (max 50MB)"
                )
            
            with open(target_path, "wb") as out:
                out.write(content)
            saved_paths.append(target_path)
    except Exception as e:
        # Clean up partially-saved files
        for p in saved_paths:
            if p.exists():
                p.unlink()
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"Failed to save files: {str(e)}")
    
    # --- Index the new files (only the new ones, not the whole folder) ---
    new_docs = []
    failed_files = []
    for path in saved_paths:
        try:
            doc = load_document(path)
            new_docs.append(doc)
        except Exception as e:
            failed_files.append({"file": path.name, "error": str(e)})
    
    if new_docs:
        chunks = chunk_documents(new_docs, chunk_size=300, overlap=30)
        chunks = embed_chunks(chunks)
        chunks_added = index_chunks(chunks, collection_name=name)
    else:
        chunks_added = 0
    
    # --- Update project's updated_at timestamp ---
    update_project(name, description=metadata.get("description", ""))
    
    return {
        "status": "uploaded",
        "files_saved": len(saved_paths),
        "documents_loaded": len(new_docs),
        "chunks_added": chunks_added,
        "renames": saved_renames,
        "failed_files": failed_files,
    }

@app.post("/chats/{session_id}/upload")
async def upload_to_chat(
    session_id: str,
    files: List[UploadFile] = File(...),
):
    """
    Upload one or more files to a specific chat session (temporary scope).
    
    Files are chunked + embedded + stored in a per-session ChromaDB collection.
    Files are NOT saved to disk — only their chunks persist.
    The session collection is destroyed when the chat is deleted.
    """
    from pathlib import Path
    from io import BytesIO
    from chatbot import session_collection_name
    from chunker import chunk_documents
    from embedder import embed_chunks
    from vector_store import index_chunks
    from loader import load_document
    import tempfile
    
    # Validate session exists
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail=f"Chat session '{session_id}' not found")
    
    session = sessions[session_id]
    
    if not files:
        raise HTTPException(status_code=400, detail="At least one file is required")
    
    # Validate file types
    SUPPORTED_EXTENSIONS = {'.txt', '.md', '.pdf', '.docx', '.pptx', '.xlsx'}
    MAX_FILE_SIZE = 50 * 1024 * 1024
    
    for f in files:
        ext = Path(f.filename).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type: {f.filename}"
            )
    
    # Process each file: save to temp, load, chunk, then discard the file
    new_docs = []
    failed_files = []
    
    for f in files:
        content = await f.read()
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(status_code=400, detail=f"File too large: {f.filename} (max 50MB)")
        
        # Save to temp file just long enough to parse it
        ext = Path(f.filename).suffix.lower()
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
                tmp.write(content)
                tmp_path = Path(tmp.name)
            
            doc = load_document(tmp_path)
            # Override the metadata to use the original filename (not the temp name)
            doc["metadata"]["file_name"] = f.filename
            doc["metadata"]["source_path"] = f"<chat-attachment:{f.filename}>"
            new_docs.append(doc)
        except Exception as e:
            failed_files.append({"file": f.filename, "error": str(e)})
        finally:
            # Always clean up the temp file
            try:
                tmp_path.unlink()
            except Exception:
                pass
    
    # Index into the session's collection
    coll_name = session_collection_name(session_id)
    chunks_added = 0
    
    if new_docs:
        chunks = chunk_documents(new_docs, chunk_size=300, overlap=30)
        chunks = embed_chunks(chunks)
        chunks_added = index_chunks(chunks, collection_name=coll_name)
    
    # Update the session's attached_files list
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    for f in files:
        if not any(failed["file"] == f.filename for failed in failed_files):
            # Count chunks per file (approximate — based on returned chunks)
            file_chunks = sum(
                1 for doc in new_docs 
                if doc["metadata"]["file_name"] == f.filename
            )
            session.attached_files.append({
                "filename": f.filename,
                "uploaded_at": now,
            })
    
    session.save()
    
    return {
        "status": "attached",
        "session_id": session_id,
        "chunks_added": chunks_added,
        "files_attached": len(new_docs),
        "failed_files": failed_files,
        "attached_files": session.attached_files,
    }
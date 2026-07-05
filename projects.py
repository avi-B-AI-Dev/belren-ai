"""
Project metadata management.

A "project" represents a named document collection with associated metadata.
Each project has:
  - A name (matches the ChromaDB collection name)
  - A source_folder (where its documents live on disk)
  - Timestamps and optional description

Metadata is stored as JSON files in projects/<name>.json.
The vector data itself still lives in chroma_db/ (managed by vector_store.py).
"""

import json
from pathlib import Path
from datetime import datetime, timezone

# Where project metadata JSON files live
PROJECTS_DIR = Path(__file__).parent / "projects"
PROJECTS_DIR.mkdir(exist_ok=True)


def _project_path(name):
    """Return the file path for a project's metadata JSON."""
    return PROJECTS_DIR / f"{name}.json"


def create_project(name, source_folder, description=""):
    """
    Create a new project metadata file.
    
    Args:
        name: project name (must match the ChromaDB collection name)
        source_folder: absolute path to the folder containing documents
        description: optional human-readable description
    
    Returns:
        dict with the project metadata
    
    Raises:
        ValueError if a project with this name already exists
    """
    path = _project_path(name)
    if path.exists():
        raise ValueError(f"Project '{name}' already exists")
    
    now = datetime.now(timezone.utc).isoformat()
    metadata = {
        "name": name,
        "source_folder": str(source_folder),
        "created_at": now,
        "updated_at": now,
        "description": description,
    }
    
    with open(path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
    
    return metadata


def get_project(name):
    """
    Load a project's metadata. Returns None if not found.
    """
    path = _project_path(name)
    if not path.exists():
        return None
    
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def list_projects():
    """
    Return a list of all project metadata dicts, sorted by created_at descending.
    """
    projects = []
    for path in PROJECTS_DIR.glob("*.json"):
        try:
            with open(path, "r", encoding="utf-8") as f:
                projects.append(json.load(f))
        except Exception as e:
            print(f"⚠️  Failed to load project {path.name}: {e}")
    
    # Newest first
    projects.sort(key=lambda p: p.get("created_at", ""), reverse=True)
    return projects


def update_project(name, **updates):
    """
    Update a project's metadata. Pass any fields to change as keyword args.
    Refreshes updated_at automatically.
    """
    metadata = get_project(name)
    if metadata is None:
        raise ValueError(f"Project '{name}' not found")
    
    metadata.update(updates)
    metadata["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    path = _project_path(name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
    
    return metadata


def delete_project_metadata(name):
    """
    Delete the metadata file for a project. Does NOT delete the ChromaDB collection
    or the source folder — that's the caller's responsibility.
    """
    path = _project_path(name)
    if path.exists():
        path.unlink()
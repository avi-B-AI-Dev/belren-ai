import chromadb
from pathlib import Path
from embedder import embed_text

# Where the database files will be stored (a folder in our project)
DB_PATH = Path(__file__).parent / "chroma_db"

# Cache the client so we only create it once per session
_client = None


def get_client():
    """
    Get the ChromaDB client, creating it on first call.
    The client points at our local chroma_db/ folder.
    """
    global _client
    if _client is None:
        DB_PATH.mkdir(exist_ok=True)
        _client = chromadb.PersistentClient(path=str(DB_PATH))
    return _client


def get_or_create_collection(name):
    """
    Get a named collection from the database, creating it if needed.
    
    A collection is like a "project" - a named container of chunks.
    Different folders / use cases can use different collections.
    """
    client = get_client()
    collection = client.get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"}
    )
    return collection


def index_chunks(chunks, collection_name):
    """
    Add chunks to a collection in the vector database.
    """
    collection = get_or_create_collection(collection_name)
    
    if not chunks:
        return 0
    
    ids = []
    documents = []
    embeddings = []
    metadatas = []
    
    for chunk in chunks:
        meta = chunk["metadata"]
        chunk_id = f"{meta['file_name']}::chunk_{meta['chunk_index']}"
        
        ids.append(chunk_id)
        documents.append(chunk["text"])
        embeddings.append(chunk["embedding"])
        metadatas.append(meta)
    
    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
    )
    
    return len(chunks)


def search(query, collection_name, top_k=5):
    """
    Search the collection for chunks most similar to the query.
    
    Args:
        query: The user's question or search string.
        collection_name: Which collection to search.
        top_k: How many results to return.
    
    Returns:
        A list of result dicts, each with:
          - "text": the chunk content
          - "metadata": source info dict
          - "similarity": float between 0 and 1 (higher = more similar)
    """
    collection = get_or_create_collection(collection_name)
    
    query_embedding = embed_text(query)
    
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
    )
    
    formatted = []
    for i in range(len(results["ids"][0])):
        distance = results["distances"][0][i]
        similarity = 1 - distance
        
        formatted.append({
            "text": results["documents"][0][i],
            "metadata": results["metadatas"][0][i],
            "similarity": similarity,
        })
    
    return formatted


if __name__ == "__main__":
    # Run a few search queries against the existing collection
    
    queries = [
        "How do I make biryani?",
        "What's a good vegetarian breakfast dish?",
        "How do I deep fry sweets?",
        "Tell me about marination techniques",
        "What's the weather like today?",
    ]
    
    for query in queries:
        print(f"\n{'='*60}")
        print(f"Query: {query}")
        print(f"{'='*60}")
        
        results = search(query, collection_name="recipes", top_k=3)
        
        for i, r in enumerate(results, 1):
            print(f"\n  {i}. {r['metadata']['file_name']} "
                  f"(chunk {r['metadata']['chunk_index']+1}/{r['metadata']['total_chunks']})")
            print(f"     Similarity: {r['similarity']:.3f}")
            print(f"     Preview: {r['text'][:100]}...")
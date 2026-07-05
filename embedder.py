from sentence_transformers import SentenceTransformer

# Cache the model so we only load it once
_model = None


def get_embedder(model_name="all-MiniLM-L6-v2"):
    """
    Load the embedding model (cached after first call).
    
    First call downloads the model (~80 MB) and may take a minute.
    Subsequent calls return the cached model instantly.
    """
    global _model
    if _model is None:
        print(f"Loading embedding model: {model_name}...")
        _model = SentenceTransformer(model_name)
        print("Model loaded.")
    return _model


def embed_text(text):
    """
    Convert a single text string into an embedding vector.
    
    Returns a list of 384 floats.
    """
    model = get_embedder()
    embedding = model.encode(text)
    return embedding.tolist()

def cosine_similarity(vec_a, vec_b):
    """
    Compute the cosine similarity between two embedding vectors.
    
    Returns a value between -1 and 1:
      1.0  = identical meaning
      0.0  = unrelated
     -1.0  = opposite meaning (rare in practice)
    """
    import numpy as np
    a = np.array(vec_a)
    b = np.array(vec_b)
    dot_product = np.dot(a, b)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    return float(dot_product / (norm_a * norm_b))

def embed_chunks(chunks):
    """
    Add embeddings to a list of chunks.
    
    Args:
        chunks: A list of chunk dicts (with "text" and "metadata").
    
    Returns:
        The same chunks list with an "embedding" key added to each chunk.
    """
    model = get_embedder()
    
    # Extract the text from each chunk into a single list
    texts = [chunk["text"] for chunk in chunks]
    
    # Embed all texts in one batch (much faster than one at a time)
    print(f"Embedding {len(texts)} chunks...")
    embeddings = model.encode(texts, show_progress_bar=True)
    
    # Attach each embedding to its corresponding chunk
    for chunk, embedding in zip(chunks, embeddings):
        chunk["embedding"] = embedding.tolist()
    
    return chunks

if __name__ == "__main__":
    from loader import load_folder
    from chunker import chunk_documents
    
    # Full pipeline: load → chunk → embed
    folder_path = "./sample_documents/"
    
    print("Step 1: Loading documents...")
    documents = load_folder(folder_path)
    print(f"  Loaded {len(documents)} documents")
    
    print("\nStep 2: Chunking...")
    chunks = chunk_documents(documents, chunk_size=300, overlap=30)
    print(f"  Created {len(chunks)} chunks")
    
    print("\nStep 3: Embedding...")
    chunks = embed_chunks(chunks)
    print(f"  Embedded {len(chunks)} chunks")
    
    # Inspect the first chunk
    print("\n--- First chunk inspection ---")
    first = chunks[0]
    print(f"Source: {first['metadata']['file_name']}")
    print(f"Chunk: {first['metadata']['chunk_index']+1} of {first['metadata']['total_chunks']}")
    print(f"Text length: {len(first['text'])} chars")
    print(f"Embedding dimensions: {len(first['embedding'])}")
    print(f"First 5 embedding values: {first['embedding'][:5]}")
    
    # Test retrieval: which chunk is most similar to a question?
    print("\n--- Retrieval test ---")
    question = "How do I make biryani?"
    print(f"Question: {question}")
    
    question_embedding = embed_text(question)
    
    # Compute similarity between question and every chunk
    similarities = []
    for chunk in chunks:
        sim = cosine_similarity(question_embedding, chunk["embedding"])
        similarities.append((sim, chunk))
    
    # Sort by similarity (highest first)
    similarities.sort(key=lambda x: x[0], reverse=True)
    
    print("\nTop 3 most similar chunks:")
    for sim, chunk in similarities[:3]:
        meta = chunk["metadata"]
        print(f"  Similarity {sim:.3f}: {meta['file_name']} (chunk {meta['chunk_index']+1}/{meta['total_chunks']})")
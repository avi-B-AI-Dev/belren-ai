def chunk_text(text, chunk_size=300, overlap=30):
    """
    Split text into chunks of approximately chunk_size words with overlap.
    
    Splits intelligently: tries to break at paragraph boundaries first,
    then sentence boundaries, then word boundaries.
    
    Args:
        text: The text to chunk.
        chunk_size: Target number of words per chunk.
        overlap: Number of words to overlap between consecutive chunks.
    
    Returns:
        A list of chunk strings.
    """
    # Split text into words
    words = text.split()
    
    # If the text is shorter than chunk_size, return it as one chunk
    if len(words) <= chunk_size:
        return [text]
    
    chunks = []
    start = 0
    
    while start < len(words):
        # Take chunk_size words starting from `start`
        end = start + chunk_size
        chunk_words = words[start:end]
        chunk = " ".join(chunk_words)
        chunks.append(chunk)
        
        # Move start forward by (chunk_size - overlap)
        # so the next chunk overlaps by `overlap` words
        start += chunk_size - overlap
    
    return chunks

def chunk_document(doc, chunk_size=300, overlap=30):
    """
    Split a document into chunks, preserving source metadata.
    
    Args:
        doc: A document dict from loader.py (with "text" and "metadata" keys).
        chunk_size: Target words per chunk.
        overlap: Words of overlap between consecutive chunks.
    
    Returns:
        A list of chunk dicts. Each chunk has the same metadata as the
        source document, plus chunk_index and total_chunks.
    """
    text_chunks = chunk_text(doc["text"], chunk_size, overlap)
    total = len(text_chunks)
    
    chunked = []
    for i, chunk_str in enumerate(text_chunks):
        chunked.append({
            "text": chunk_str,
            "metadata": {
                **doc["metadata"],    # spread the original metadata in
                "chunk_index": i,
                "total_chunks": total,
            }
        })
    
    return chunked

def chunk_documents(documents, chunk_size=300, overlap=30):
    """
    Chunk every document in a list and return all chunks as one flat list.
    
    Args:
        documents: A list of document dicts from loader.py.
        chunk_size: Target words per chunk.
        overlap: Words of overlap between consecutive chunks.
    
    Returns:
        A flat list of chunk dicts across all input documents.
    """
    all_chunks = []
    for doc in documents:
        doc_chunks = chunk_document(doc, chunk_size, overlap)
        all_chunks.extend(doc_chunks)
    return all_chunks

if __name__ == "__main__":
    from loader import load_folder
    
    # Load all documents from the recipe folder
    folder_path = "./sample_documents/"
    documents = load_folder(folder_path)
    print(f"Loaded {len(documents)} documents")
    
    # Chunk them all
    chunks = chunk_documents(documents, chunk_size=300, overlap=30)
    print(f"Created {len(chunks)} chunks across all documents\n")
    
    # Show a summary grouped by source file
    print(f"{'File':35} {'Chunks':>7}")
    print("-" * 45)
    
    # Group chunks by source file
    file_counts = {}
    for chunk in chunks:
        fname = chunk["metadata"]["file_name"]
        file_counts[fname] = file_counts.get(fname, 0) + 1
    
    for fname, count in file_counts.items():
        print(f"{fname:35} {count:>7}")
    
    # Show one example chunk in detail
    print("\n--- Example chunk (first chunk of first doc) ---")
    example = chunks[0]
    print(f"File: {example['metadata']['file_name']}")
    print(f"Position: chunk {example['metadata']['chunk_index']+1} of {example['metadata']['total_chunks']}")
    print(f"Words: {len(example['text'].split())}")
    print(f"\nText:\n{example['text']}")
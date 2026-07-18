import os
import sys
import json
import hashlib
import pickle
from typing import Dict, List, Any
import chromadb
from chromadb.utils import embedding_functions
from rank_bm25 import BM25Okapi

# Resolve root directory imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from ingestion.parsers import parse_document

def calculate_file_hash(file_path: str) -> str:
    """Calculates MD5 hash of a file."""
    hasher = hashlib.md5()
    with open(file_path, "rb") as f:
        buf = f.read()
        hasher.update(buf)
    return hasher.hexdigest()

def get_chroma_collection():
    """Initializes and returns the ChromaDB collection."""
    # Ensure DB directory exists
    os.makedirs(config.CHROMA_DB_DIR, exist_ok=True)
    
    # Initialize Persistent Chroma client
    client = chromadb.PersistentClient(path=config.CHROMA_DB_DIR)
    
    # Sentence Transformer embedding function
    emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=config.EMBEDDING_MODEL_NAME
    )
    
    # Get or create collection
    collection = client.get_or_create_collection(
        name="campus_documents",
        embedding_function=emb_fn
    )
    return collection

def load_file_hashes() -> Dict[str, str]:
    """Loads existing file hashes from disk."""
    if os.path.exists(config.HASHES_FILE_PATH):
        try:
            with open(config.HASHES_FILE_PATH, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_file_hashes(hashes: Dict[str, str]):
    """Saves file hashes to disk."""
    os.makedirs(os.path.dirname(config.HASHES_FILE_PATH), exist_ok=True)
    with open(config.HASHES_FILE_PATH, "w") as f:
        json.dump(hashes, f, indent=4)

def rebuild_bm25_index(collection):
    """Rebuilds the BM25 index using all active chunks in ChromaDB."""
    # Retrieve all documents from ChromaDB
    results = collection.get()
    ids = results.get("ids", [])
    documents = results.get("documents", [])
    metadatas = results.get("metadatas", [])
    
    if not ids:
        print("No documents found in database. BM25 index will not be created.")
        # If empty, delete existing bm25 file if any
        if os.path.exists(config.BM25_INDEX_PATH):
            try:
                os.remove(config.BM25_INDEX_PATH)
            except Exception:
                pass
        return
        
    print(f"Rebuilding BM25 index with {len(ids)} chunks...")
    
    # Tokenize corpus for BM25
    tokenized_corpus = []
    chunks = []
    
    for doc_id, doc_text, meta in zip(ids, documents, metadatas):
        tokenized_corpus.append(doc_text.lower().split())
        chunks.append({
            "id": doc_id,
            "content": doc_text,
            "metadata": meta
        })
        
    bm25_obj = BM25Okapi(tokenized_corpus)
    
    # Save the BM25 index and corresponding chunks payload
    payload = {
        "bm25_index": bm25_obj,
        "chunks": chunks
    }
    
    os.makedirs(os.path.dirname(config.BM25_INDEX_PATH), exist_ok=True)
    with open(config.BM25_INDEX_PATH, "wb") as f:
        pickle.dump(payload, f)
    print("BM25 index successfully saved.")

def run_ingestion():
    """Main function to scan, hash, parse, embed, and index new/changed files."""
    print("Starting Campus Intelligence Ingestion...")
    collection = get_chroma_collection()
    hashes = load_file_hashes()
    
    new_hashes = {}
    updated_files = 0
    deleted_files = 0
    
    # Scan files in data directory
    if not os.path.exists(config.DATA_DIR):
        os.makedirs(config.DATA_DIR, exist_ok=True)
        print(f"Data directory created at: {config.DATA_DIR}. Please place documents here.")
        return
        
    # Get all current files in the subdirectories
    current_files = []
    for root, _, files in os.walk(config.DATA_DIR):
        for file in files:
            if file.lower().endswith((".txt", ".pdf", ".md")):
                current_files.append(os.path.join(root, file))
                
    # Detect deleted files from index
    existing_tracked_files = list(hashes.keys())
    for file_path in existing_tracked_files:
        if not os.path.exists(file_path):
            filename = os.path.basename(file_path)
            print(f"Detected deleted file: {filename}. Cleaning index...")
            # Delete from ChromaDB where source metadata matches filename
            collection.delete(where={"source": filename})
            del hashes[file_path]
            deleted_files += 1
            
    # Process current files
    for file_path in current_files:
        file_hash = calculate_file_hash(file_path)
        filename = os.path.basename(file_path)
        
        # Check if hash changed or is new
        if file_path not in hashes or hashes[file_path] != file_hash:
            print(f"Processing new or updated file: {filename}")
            
            # If updated, delete previous records of this file from Chroma
            if file_path in hashes:
                collection.delete(where={"source": filename})
                
            # Parse document into chunks with metadata
            chunks = parse_document(file_path)
            if not chunks:
                print(f"Warning: No valid text chunked from {filename}.")
                hashes[file_path] = file_hash
                continue
                
            # Prepare batches for insertion
            ids = [c["metadata"]["chunk_id"] for c in chunks]
            documents = [c["content"] for c in chunks]
            metadatas = [c["metadata"] for c in chunks]
            
            # Upsert into ChromaDB
            collection.add(
                ids=ids,
                documents=documents,
                metadatas=metadatas
            )
            
            hashes[file_path] = file_hash
            updated_files += 1
        else:
            # File unchanged, retain current hash
            pass
            
    # Save the updated hashes mapping
    save_file_hashes(hashes)
    
    # Rebuild BM25 index if there were changes
    if updated_files > 0 or deleted_files > 0 or not os.path.exists(config.BM25_INDEX_PATH):
        rebuild_bm25_index(collection)
        print(f"Ingestion complete. Updated/Added: {updated_files}, Deleted: {deleted_files} files.")
    else:
        print("No changes detected. Database is up to date.")

if __name__ == "__main__":
    run_ingestion()

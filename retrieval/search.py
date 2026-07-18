import os
import sys
import pickle
import math
import numpy as np
from typing import List, Dict, Any, Tuple
from sentence_transformers import CrossEncoder

# Resolve root directory imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from ingestion.ingest import get_chroma_collection
from retrieval.hyde import generate_hypothetical_document

# Lazy loading cross-encoder model to save memory during startup
_cross_encoder_model = None

def get_cross_encoder() -> CrossEncoder:
    """Helper to lazily load and return the CrossEncoder model."""
    global _cross_encoder_model
    if _cross_encoder_model is None:
        print(f"Loading Cross-Encoder model: {config.CROSS_ENCODER_MODEL_NAME}...")
        _cross_encoder_model = CrossEncoder(config.CROSS_ENCODER_MODEL_NAME)
    return _cross_encoder_model

def sigmoid(x: float) -> float:
    """Maps any raw real-valued score to [0, 1]."""
    try:
        return 1.0 / (1.0 + math.exp(-x))
    except OverflowError:
        return 0.0 if x < 0 else 1.0

def load_bm25_index() -> Tuple[Any, List[Dict[str, Any]]]:
    """Loads the BM25 index and document mapping from disk."""
    if os.path.exists(config.BM25_INDEX_PATH):
        try:
            with open(config.BM25_INDEX_PATH, "rb") as f:
                payload = pickle.load(f)
                return payload.get("bm25_index"), payload.get("chunks", [])
        except Exception as e:
            print(f"Error loading BM25 index: {e}")
            return None, []
    return None, []

def vector_search(query: str, collection, top_n: int = 20) -> List[Dict[str, Any]]:
    """Runs vector search on ChromaDB."""
    try:
        results = collection.query(
            query_texts=[query],
            n_results=top_n
        )
        
        docs = []
        ids = results.get("ids", [[]])[0]
        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]
        
        for idx in range(len(ids)):
            docs.append({
                "id": ids[idx],
                "content": documents[idx],
                "metadata": metadatas[idx],
                "distance": distances[idx]
            })
        return docs
    except Exception as e:
        print(f"Error during vector search: {e}")
        return []

def bm25_search(query: str, bm25_obj, chunks: List[Dict[str, Any]], top_n: int = 20) -> List[Dict[str, Any]]:
    """Runs keyword search using BM25."""
    if not bm25_obj or not chunks:
        return []
        
    tokenized_query = query.lower().split()
    scores = bm25_obj.get_scores(tokenized_query)
    
    # Pair score with chunk index
    scored_chunks = []
    for idx, score in enumerate(scores):
        if score > 0:  # Only keep chunks with positive keyword match
            scored_chunks.append((score, chunks[idx]))
            
    # Sort by score descending
    scored_chunks.sort(key=lambda x: x[0], reverse=True)
    
    # Return formatted results
    results = []
    for score, chunk in scored_chunks[:top_n]:
        results.append({
            "id": chunk["id"],
            "content": chunk["content"],
            "metadata": chunk["metadata"],
            "bm25_score": score
        })
    return results

def reciprocal_rank_fusion(vector_results: List[Dict[str, Any]], bm25_results: List[Dict[str, Any]], top_n: int = 15) -> List[Dict[str, Any]]:
    """Combines vector search and BM25 search results using Reciprocal Rank Fusion (RRF)."""
    rrf_scores = {}
    doc_lookup = {}
    
    # Assign lookups
    for rank, doc in enumerate(vector_results):
        doc_id = doc["id"]
        doc_lookup[doc_id] = doc
        rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + (1.0 / (config.RRF_K + rank + 1))
        
    for rank, doc in enumerate(bm25_results):
        doc_id = doc["id"]
        doc_lookup[doc_id] = doc
        rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + (1.0 / (config.RRF_K + rank + 1))
        
    # Sort document IDs by combined RRF score
    sorted_ids = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)
    
    # Retrieve docs in sorted order
    fused_results = []
    for doc_id in sorted_ids[:top_n]:
        fused_results.append(doc_lookup[doc_id])
        
    return fused_results

def rerank_documents(query: str, documents: List[Dict[str, Any]], top_n: int = 5) -> Tuple[List[Dict[str, Any]], float]:
    """Reranks documents using the CrossEncoder model and returns documents with confidence scores."""
    if not documents:
        return [], 0.0
        
    encoder = get_cross_encoder()
    
    # Prepare query-doc pairs for cross-encoder
    pairs = [[query, doc["content"]] for doc in documents]
    
    # Predict relevance scores
    scores = encoder.predict(pairs)
    
    # Assign scores and map to confidence
    for idx, doc in enumerate(documents):
        doc["cross_encoder_score"] = float(scores[idx])
        doc["confidence"] = sigmoid(float(scores[idx]))
        
    # Sort documents by score descending
    documents.sort(key=lambda x: x["cross_encoder_score"], reverse=True)
    
    # Top candidate confidence acts as the retrieval pipeline confidence score
    top_confidence = documents[0]["confidence"] if documents else 0.0
    
    return documents[:top_n], top_confidence

def retrieve_context(query: str, collection=None, bm25_obj=None, chunks=None, bypass_hyde: bool = False) -> Dict[str, Any]:
    """
    Main hybrid retrieval function with confidence score and optional automatic HyDE query rewriting.
    Returns:
        Dict: {
            "query": original_query,
            "used_query": query,
            "documents": List of top documents with metadata and confidence,
            "confidence_score": float [0.0 - 1.0],
            "hyde_triggered": bool
        }
    """
    if collection is None:
        collection = get_chroma_collection()
    if bm25_obj is None or chunks is None:
        bm25_obj, chunks = load_bm25_index()
        
    # First search attempt with original query
    vec_res = vector_search(query, collection)
    bm25_res = bm25_search(query, bm25_obj, chunks)
    
    fused = reciprocal_rank_fusion(vec_res, bm25_res)
    reranked, confidence = rerank_documents(query, fused)
    
    hyde_triggered = False
    used_query = query
    
    # Trigger HyDE query expansion if initial confidence is poor and not bypassed
    if confidence < config.CRAG_CONFIDENCE_THRESHOLD and not bypass_hyde and config.GOOGLE_API_KEY:
        print(f"Confidence score {confidence:.3f} is below threshold {config.CRAG_CONFIDENCE_THRESHOLD}. Triggering HyDE...")
        hypothetical_doc = generate_hypothetical_document(query)
        
        if hypothetical_doc != query:
            # Rerun search with hypothetical document
            vec_res_hyde = vector_search(hypothetical_doc, collection)
            # Combine vector search from HyDE with original BM25 results (BM25 matches keywords, Vector matches semantic)
            fused_hyde = reciprocal_rank_fusion(vec_res_hyde, bm25_res)
            reranked_hyde, confidence_hyde = rerank_documents(query, fused_hyde)
            
            # Use HyDE results if they improve the confidence score
            if confidence_hyde > confidence:
                print(f"HyDE improved confidence from {confidence:.3f} to {confidence_hyde:.3f}.")
                reranked = reranked_hyde
                confidence = confidence_hyde
                used_query = hypothetical_doc
                hyde_triggered = True
            else:
                print(f"HyDE did not improve confidence ({confidence_hyde:.3f} vs {confidence:.3f}). Retaining original results.")
                
    return {
        "query": query,
        "used_query": used_query,
        "documents": reranked,
        "confidence_score": confidence,
        "hyde_triggered": hyde_triggered
    }

if __name__ == "__main__":
    # Test retrieval pipeline
    print("Testing retrieval pipeline...")
    res = retrieve_context("When are the B.Tech end semester exams starting?")
    print(f"Confidence Score: {res['confidence_score']:.3f}")
    print(f"HyDE Triggered: {res['hyde_triggered']}")
    if res['documents']:
        print(f"Top Doc: {res['documents'][0]['content'][:150]}...")
    else:
        print("No documents retrieved.")

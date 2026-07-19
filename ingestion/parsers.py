import os
import re
import datetime
from typing import List, Dict, Any
from pypdf import PdfReader
import config

def extract_text_from_pdf(file_path: str) -> str:
    """Extracts all text from a PDF file."""
    reader = PdfReader(file_path)
    text = ""
    for page in reader.pages:
        page_text = page.extract_text()
        if page_text:
            text += page_text + "\n"
    return text

def extract_text_from_txt(file_path: str) -> str:
    """Extracts text from a plain text file."""
    with open(file_path, "r", encoding="utf-8") as f:
        return f.read()

def split_text_into_chunks(text: str, chunk_size: int = config.CHUNK_SIZE, overlap: int = config.CHUNK_OVERLAP) -> List[str]:
    """Splits text into chunks of approximately chunk_size words with overlap."""
    words = text.split()
    if not words:
        return []
        
    chunks = []
    i = 0
    while i < len(words):
        chunk_words = words[i:i + chunk_size]
        chunks.append(" ".join(chunk_words))
        i += (chunk_size - overlap)
        
    return chunks

def extract_metadata_from_text(text: str, file_path: str) -> Dict[str, Any]:
    """Extracts date, branch, semester, category, and source metadata from text."""
    metadata = {
        "source": os.path.basename(file_path),
        "doc_type": "general",
        "date": "unknown",
        "branch": "all",
        "semester": "all"
    }

    # Extract doc_type from folder name
    parent_folder = os.path.basename(os.path.dirname(file_path))
    if parent_folder and parent_folder != "data" and parent_folder != os.path.basename(config.DATA_DIR):
        metadata["doc_type"] = parent_folder

    # Regex for Date extraction: YYYY-MM-DD or DD-MM-YYYY
    date_patterns = [
        r"(?:Date|DATE|date):\s*(\d{4}-\d{2}-\d{2})",
        r"(?:Date|DATE|date):\s*(\d{2}-\d{2}-\d{4})",
        r"\b(\d{4}-\d{2}-\d{2})\b"
    ]
    for pattern in date_patterns:
        match = re.search(pattern, text)
        if match:
            metadata["date"] = match.group(1)
            break
            
    if metadata["date"] == "unknown":
        # Check file creation time or today's date
        try:
            mtime = os.path.getmtime(file_path)
            metadata["date"] = datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d")
        except Exception:
            metadata["date"] = datetime.date.today().strftime("%Y-%m-%d")

    # Branch extraction
    branches = []
    text_lower = text.lower()
    for branch_name in ["cse", "ece", "me", "ce", "mca", "b.tech", "m.tech"]:
        if branch_name in text_lower:
            branches.append(branch_name.upper())
    if branches:
        metadata["branch"] = ", ".join(branches)

    # Semester extraction
    semesters = []
    sem_matches = re.findall(r"(?:semester|sem|semesters)\s*(\d+)", text_lower)
    for match in sem_matches:
        semesters.append(match)
    if semesters:
        metadata["semester"] = ", ".join(sorted(list(set(semesters))))

    return metadata

def parse_document(file_path: str) -> List[Dict[str, Any]]:
    """Parses a document (txt or pdf), splits it into chunks and attaches metadata."""
    ext = os.path.splitext(file_path)[1].lower()
    
    if ext == ".pdf":
        text = extract_text_from_pdf(file_path)
    elif ext in [".txt", ".md"]:
        text = extract_text_from_txt(file_path)
    else:
        # Ignore unsupported extensions
        return []
        
    if not text.strip():
        return []
        
    chunks = split_text_into_chunks(text)
    metadata_base = extract_metadata_from_text(text, file_path)
    
    parsed_chunks = []
    for idx, chunk in enumerate(chunks):
        chunk_metadata = metadata_base.copy()
        chunk_metadata["chunk_id"] = f"{metadata_base['source']}_chunk_{idx}"
        parsed_chunks.append({
            "content": chunk,
            "metadata": chunk_metadata
        })
        
    return parsed_chunks

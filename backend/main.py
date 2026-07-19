import os
import sys
import shutil
import re
import datetime
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, Depends, UploadFile, File, Form, HTTPException, status, Request
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

def sanitize_category_name(name: str) -> str:
    # Convert to lowercase
    name = name.lower()
    # Replace spaces and hyphens with underscores
    name = name.replace(" ", "_").replace("-", "_")
    # Strip any characters that are not alphanumeric or underscores
    name = re.sub(r"[^a-z0-9_]", "", name)
    # Strip leading/trailing underscores
    name = name.strip("_")
    return name

# Resolve root directory imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from backend.auth import (
    UserRegister,
    UserLogin,
    get_current_user,
    RoleChecker,
    load_users,
    save_users,
    get_password_hash,
    verify_password,
    create_access_token
)
from backend.cache import cache
from backend.rate_limiter import rate_limit_by_ip
from ingestion.ingest import run_ingestion, get_chroma_collection
from ingestion.parsers import split_text_into_chunks, extract_text_from_pdf
from retrieval.search import retrieve_context
from agent.graph import run_agent
from chromadb.utils import embedding_functions
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate

app = FastAPI(
    title="Campus Intelligence AI System API",
    description="Full-stack RAG-and-agent platform for university documents and notifications.",
    version="1.0.0"
)

# Enable CORS for frontend dashboard connection
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root():
    return {
        "status": "online",
        "message": "Campus Intelligence AI System API is running. Go to /docs for API documentation."
    }

# Pydantic schemas for Chat
class ChatQuery(BaseModel):
    query: str
    private_qa: bool = False

# Auth Routes
@app.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(user_data: UserRegister):
    users = load_users()
    if user_data.username in users:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered"
        )
        
    hashed_password = get_password_hash(user_data.password)
    new_user = {
        "username": user_data.username,
        "hashed_password": hashed_password,
        "role": user_data.role,
        "branch": user_data.branch or "all",
        "semester": str(user_data.semester or "all"),
        "interests": user_data.interests or [],
        "cgpa": user_data.cgpa or 7.0,
        "backlogs": user_data.backlogs or 0
    }
    users[user_data.username] = new_user
    save_users(users)
    return {"message": "User registered successfully"}

@app.post("/auth/login")
def login(login_data: UserLogin):
    users = load_users()
    user = users.get(login_data.username)
    if not user or not verify_password(login_data.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password"
        )
        
    access_token = create_access_token(
        data={
            "sub": user["username"],
            "role": user["role"],
            "branch": user["branch"],
            "semester": user["semester"]
        }
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "role": user["role"],
        "username": user["username"]
    }

# Chat Route
@app.post("/chat", dependencies=[Depends(rate_limit_by_ip)])
def chat(payload: ChatQuery, current_user: Dict[str, Any] = Depends(get_current_user)):
    query = payload.query
    private_qa = payload.private_qa
    username = current_user["username"]
    
    # Define cache key
    cache_key = f"chat:{username}:{private_qa}:{query}"
    cached_val = cache.get(cache_key)
    if cached_val:
        print(f"Cache hit for key: {cache_key}")
        return cached_val

    # If it is private QA, retrieve from student-specific collection and use direct QA LLM
    if private_qa:
        if current_user["role"] != "student":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Private Q&A is only available for students."
            )
            
        print(f"Private Q&A: Querying private documents for {username}...")
        collection_name = f"student_private_{username}"
        
        # Load Chroma collection dynamically
        try:
            import chromadb
            client = chromadb.PersistentClient(path=config.CHROMA_DB_DIR)
            emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name=config.EMBEDDING_MODEL_NAME
            )
            private_collection = client.get_or_create_collection(
                name=collection_name,
                embedding_function=emb_fn
            )
            
            # Query private collection (no BM25 for private uploads)
            res = private_collection.query(query_texts=[query], n_results=5)
            
            docs = []
            ids = res.get("ids", [[]])[0]
            documents = res.get("documents", [[]])[0]
            metadatas = res.get("metadatas", [[]])[0]
            
            for idx in range(len(ids)):
                docs.append({
                    "id": ids[idx],
                    "content": documents[idx],
                    "metadata": metadatas[idx]
                })
                
            if not docs:
                answer = "No matching private documents found. Please upload a PDF file first."
            else:
                context = "\n\n".join([d["content"] for d in docs])
                if config.GOOGLE_API_KEY:
                    llm = ChatGoogleGenerativeAI(model=config.GEMINI_MODEL_NAME, google_api_key=config.GOOGLE_API_KEY, temperature=0.2)
                    prompt = ChatPromptTemplate.from_template(
                        "You are an assistant answering questions about the user's private uploaded document. "
                        "Answer based ONLY on the context below. If you don't know, say so.\n\n"
                        "Context:\n{context}\n\n"
                        "Question: {query}\n\nAnswer:"
                    )
                    chain = prompt | llm
                    response = chain.invoke({"query": query, "context": context})
                    answer = response.content
                else:
                    answer = f"Found matching chunks in your private file:\n{context[:300]}..."
                    
            response_payload = {
                "answer": answer,
                "sources": docs,
                "confidence": 1.0,
                "private_qa": True
            }
            # Cache private response
            cache.set(cache_key, response_payload, expire=300)
            return response_payload
            
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error accessing private collection: {e}"
            )
            
    # Standard query via LangGraph agent
    try:
        agent_res = run_agent(
            query=query,
            role=current_user["role"],
            branch=current_user.get("branch", "all"),
            semester=current_user.get("semester", "all"),
            interests=current_user.get("interests", []),
            cgpa=current_user.get("cgpa", 7.0),
            backlogs=current_user.get("backlogs", 0)
        )
        
        response_payload = {
            "answer": agent_res["answer"],
            "sources": agent_res["retrieved_docs"] + agent_res["web_docs"],
            "confidence": agent_res["confidence"],
            "private_qa": False
        }
        
        # Cache standard response
        cache.set(cache_key, response_payload, expire=600)
        return response_payload
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Agent workflow execution error: {e}"
        )

# Student PDF Upload Route
@app.post("/documents/upload", dependencies=[Depends(rate_limit_by_ip)])
async def upload_student_document(
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    if current_user["role"] != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Private PDF upload is restricted to students."
        )
        
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are supported for personal Q&A."
        )
        
    username = current_user["username"]
    
    # Save file temporarily to extract text
    temp_dir = os.path.join(config.DB_DIR, "temp")
    os.makedirs(temp_dir, exist_ok=True)
    temp_file_path = os.path.join(temp_dir, f"{username}_{file.filename}")
    
    try:
        with open(temp_file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        # Parse and chunk text
        text = extract_text_from_pdf(temp_file_path)
        if not text.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded PDF file contains no readable text."
            )
            
        chunks = split_text_into_chunks(text)
        
        # Initialize student private collection in ChromaDB
        import chromadb
        client = chromadb.PersistentClient(path=config.CHROMA_DB_DIR)
        emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=config.EMBEDDING_MODEL_NAME
        )
        collection_name = f"student_private_{username}"
        private_collection = client.get_or_create_collection(
            name=collection_name,
            embedding_function=emb_fn
        )
        
        # Add chunks
        ids = [f"{username}_{file.filename}_chunk_{idx}" for idx in range(len(chunks))]
        metadatas = [{"source": file.filename, "is_private": True, "owner": username} for _ in chunks]
        
        private_collection.add(
            ids=ids,
            documents=chunks,
            metadatas=metadatas
        )
        
        return {
            "message": f"Successfully parsed and indexed private document: {file.filename}",
            "chunks_count": len(chunks)
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error indexing private file: {e}"
        )
    finally:
        # Clean up temp file
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)

# Admin Document Upload Route
@app.post("/documents/admin/upload", dependencies=[Depends(rate_limit_by_ip)])
async def upload_admin_document(
    category: str = Form(...),
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(RoleChecker(["admin"]))
):
    category = sanitize_category_name(category)
    if not category:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid category name after sanitization."
        )
        
    # Save file to appropriate data subdirectory
    category_dir = os.path.join(config.DATA_DIR, category)
    os.makedirs(category_dir, exist_ok=True)
    target_path = os.path.join(category_dir, file.filename)
    
    try:
        with open(target_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        # Re-run system ingestion incrementally
        run_ingestion()
        
        return {
            "message": f"Successfully uploaded '{file.filename}' to '{category}' and rebuilt search indices."
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to ingest admin document: {e}"
        )

@app.get("/documents/categories")
def get_categories(current_user: Dict[str, Any] = Depends(get_current_user)):
    built_in = ["notices", "placement", "faculty", "calendar", "fee_structure", "club_events"]
    categories = set(built_in)
    if os.path.exists(config.DATA_DIR):
        for entry in os.scandir(config.DATA_DIR):
            if entry.is_dir():
                categories.add(entry.name)
    return sorted(list(categories))

@app.get("/documents")
def list_documents(current_user: Dict[str, Any] = Depends(get_current_user)):
    documents = []
    if not os.path.exists(config.DATA_DIR):
        return documents
        
    for root, _, files in os.walk(config.DATA_DIR):
        for file in files:
            if file.lower().endswith((".txt", ".pdf", ".md")):
                file_path = os.path.join(root, file)
                category = os.path.basename(root)
                if category == "data" or category == os.path.basename(config.DATA_DIR):
                    category = "general"
                try:
                    mtime = os.path.getmtime(file_path)
                    upload_date = datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d")
                    size = os.path.getsize(file_path)
                except Exception:
                    upload_date = "unknown"
                    size = 0
                
                documents.append({
                    "name": file,
                    "category": category,
                    "upload_date": upload_date,
                    "size": size
                })
    return documents

@app.get("/documents/download/{category}/{filename}")
def download_document(
    category: str,
    filename: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    # Sanitize inputs to prevent directory traversal
    category = os.path.basename(category)
    filename = os.path.basename(filename)
    
    file_path = os.path.join(config.DATA_DIR, category, filename)
    real_path = os.path.abspath(file_path)
    real_data_dir = os.path.abspath(config.DATA_DIR)
    
    if not real_path.startswith(real_data_dir):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Path traversal detected."
        )
        
    if not os.path.exists(real_path) or os.path.isdir(real_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found."
        )
        
    return FileResponse(
        path=real_path,
        filename=filename
    )

def check_branch_match(user_branch: str, doc_branch: str) -> bool:
    user_branch = user_branch.lower()
    doc_branch = doc_branch.lower()
    if user_branch == "all" or doc_branch == "all":
        return True
    user_branches = {b.strip() for b in user_branch.split(",") if b.strip()}
    doc_branches = {b.strip() for b in doc_branch.split(",") if b.strip()}
    if user_branches.intersection(doc_branches):
        return True
    btech_branches = {"cse", "ece", "me", "ce"}
    if "b.tech" in doc_branches and user_branches.intersection(btech_branches):
        return True
    if "b.tech" in user_branches and doc_branches.intersection(btech_branches):
        return True
    if "m.tech" in doc_branches and user_branches.intersection(btech_branches):
        return True
    if "m.tech" in user_branches and doc_branches.intersection(btech_branches):
        return True
    return False

def check_semester_match(user_sem: str, doc_sem: str) -> bool:
    user_sem = user_sem.lower()
    doc_sem = doc_sem.lower()
    if user_sem == "all" or doc_sem == "all":
        return True
    user_sems = {s.strip() for s in user_sem.split(",") if s.strip()}
    doc_sems = {s.strip() for s in doc_sem.split(",") if s.strip()}
    return bool(user_sems.intersection(doc_sems))

# Personalized Notifications Feed Route
@app.get("/notifications")
def get_notifications(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_branch = current_user.get("branch", "all").lower()
    user_sem = str(current_user.get("semester", "all")).lower()
    user_interests = [i.lower() for i in current_user.get("interests", [])]
    
    # Load all documents from collection
    collection = get_chroma_collection()
    results = collection.get()
    
    documents = results.get("documents", [])
    metadatas = results.get("metadatas", [])
    
    # Filter documents based on role permissions and tags
    alerts = []
    
    for doc, meta in zip(documents, metadatas):
        doc_type = meta.get("doc_type", "general")
        
        # Don't show student private files in notification stream
        if meta.get("is_private"):
            continue
            
        # Extract branch and semester checks
        doc_branch = meta.get("branch", "all").lower()
        doc_sem = str(meta.get("semester", "all")).lower()
        
        # 1. Branch match logic (all, or specific branch matches)
        branch_matches = check_branch_match(user_branch, doc_branch)
                          
        # 2. Semester match logic
        sem_matches = check_semester_match(user_sem, doc_sem)
                       
        # 3. Club Events interest match logic
        interest_matches = False
        if doc_type == "club_events" and user_interests:
            doc_content_lower = doc.lower()
            if any(interest in doc_content_lower for interest in user_interests):
                interest_matches = True
                
        # Include notices and fee calendars matching branch/semester, and matching events
        if (doc_type in ["notices", "calendar", "fee_structure"] and branch_matches and sem_matches) or \
           (doc_type == "club_events" and (interest_matches or (branch_matches and sem_matches))):
            
            alerts.append({
                "source": meta.get("source"),
                "category": doc_type,
                "date": meta.get("date"),
                "content": doc
            })
            
    # Sort alerts by date descending (latest first)
    alerts.sort(key=lambda x: x["date"], reverse=True)
    
    # Limit to top 10 alerts
    top_alerts = alerts[:10]
    
    # Generate a personalized summary paragraph using Gemini if alerts exist
    summary_paragraph = "No recent personalized notices or events found for your profile."
    if top_alerts and config.GOOGLE_API_KEY:
        try:
            llm = ChatGoogleGenerativeAI(model=config.GEMINI_MODEL_NAME, google_api_key=config.GOOGLE_API_KEY, temperature=0.3)
            prompt = ChatPromptTemplate.from_template(
                "You are an assistant delivering a personalized daily summary. "
                "Below are recent university announcements and events matching the student's branch ({branch}), "
                "semester ({semester}), and interests ({interests}). "
                "Write a warm, concise daily briefing paragraph summarizing the most urgent notifications and events "
                "for this student. Limit the response to a single paragraph of 4-5 sentences.\n\n"
                "Announcements:\n{alerts_text}\n\nPersonal Briefing:"
            )
            alerts_text = "\n---\n".join([f"[{a['category'].upper()} - {a['date']}] {a['content'][:200]}..." for a in top_alerts])
            chain = prompt | llm
            res = chain.invoke({
                "branch": current_user.get("branch"),
                "semester": current_user.get("semester"),
                "interests": ", ".join(current_user.get("interests", [])),
                "alerts_text": alerts_text
            })
            summary_paragraph = res.content
        except Exception as e:
            summary_paragraph = f"Welcome back! You have {len(top_alerts)} personalized notifications pending in your dashboard."
            
    return {
        "user_profile": {
            "username": current_user["username"],
            "role": current_user["role"],
            "branch": current_user.get("branch"),
            "semester": current_user.get("semester"),
            "interests": current_user.get("interests")
        },
        "summary": summary_paragraph,
        "alerts": top_alerts
    }

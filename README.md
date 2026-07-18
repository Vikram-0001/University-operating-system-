# AI University Operating System (Campus Intelligence Platform)

An enterprise-level, production-ready backend that integrates campus management, intelligent document parsing, conversational AI, and multi-agent operations into a single scalable system.

## 🚀 Key Modules & Architecture

* **University AI Assistant**: Intelligently answers general campus questions (hostels, syllabus, examination regulations, calendars) using advanced hybrid retrieval.
* **Smart Document Intelligence**: Fully async PDF, DOCX, and PPTX parsing pipeline with OCR fallback, recursive text chunking, and ChromaDB vector store indexing.
* **Placement Intelligence**: Automatically checks student eligibilities (CGPA/skills) against registered recruitment drives and generates interview prep advice.
* **Career Advisor**: Auto-generates personalized learning roadmaps, gaps analysis, certifications, and project recommendations.
* **Faculty Assistant**: Automatically compiles lesson outlines, assignments, and mock multiple-choice question quizzes based on course text topics.
* **Research Assistant**: Formulates comparative research synthesis matrices and extracts citation/bibliography strings.
* **Notice Intelligence**: Automatically detects notices, circular circulars, and maps action deadlines and targeted student groups.
* **Event Recommendation Engine**: Recommends hackathons, seminars, and workshops matching student departments and skill matrices.

---

## 🛠️ Technology Stack

* **Core Backend**: FastAPI, Pydantic v2, Python 3.12+, Async SQLAlchemy (with Postgres asyncpg driver).
* **Database & Auth**: Supabase PostgreSQL and Storage buckets. Auth is verified at the API level via validated Supabase bearer JWTs.
* **Caching**: Redis asynchronous cache (semantic cached similarity responses, exact query cached endpoints, and rate-limiting counters).
* **Vector Store**: ChromaDB (abstracted behind a generic interface, allowing drop-in swaps to Qdrant or PGVector).
* **AI Orchestration**: LangGraph StateGraph, LangChain, SentenceTransformers, and OpenAI API.

---

## 📁 Project Directory Structure

```text
backend/
  ├── app/
  │   ├── main.py                # Main app entry and startup hooks (seeding)
  │   ├── api/                   # FastAPI route controllers (v1 routes)
  │   ├── core/                  # Configuration, global exceptions, logging
  │   ├── auth/                  # Supabase JWT decoders and RBAC Permission middleware
  │   ├── database/              # Async database engines and session configurations
  │   ├── models/                # SQLAlchemy database schema models
  │   ├── repositories/          # Encapsulated transactional database queries
  │   ├── services/              # Domain business log (Chat, Documents, Placements, etc.)
  │   ├── schemas/               # Request validation models using Pydantic v2
  │   ├── middleware/            # Latency logging and rate limiting middlewares
  │   ├── dependencies/          # DI yields (db session, Redis, Vector store client)
  │   ├── ai/                    # LangGraph agents, Hybrid RAG retrievers, Rerankers
  │   ├── storage/               # Supabase Storage client wrapper
  │   └── utils/                 # OCR helpers, recursive character splitters
  ├── docker/                    # Nginx proxy config templates
  ├── tests/                     # Test suites (FastAPI client test cases)
  ├── Dockerfile                 # Backend containerization file
  └── docker-compose.yml         # Container orchestrations (Redis, DB, API)
```

---

## 🛠️ Quick Start

### Step 1: Copy Environment Config
```bash
cd backend
cp .env.example .env
```
*Modify variables inside `.env` to attach your Supabase URL, JWT Secrets, and API keys.*

### Step 2: Spin up with Docker Compose
```bash
docker-compose up --build
```
Access the server APIs locally:
* **Swagger Documentation**: [http://localhost:8000/docs](http://localhost:8000/docs)
* **ReDoc Documentation**: [http://localhost:8000/redoc](http://localhost:8000/redoc)
* **Health Check**: [http://localhost:8000/health](http://localhost:8000/health)

---

## 🧪 Verification & Development

To review setup walkthrough notes and diagrams, open:
* **[Walkthrough Guide](file:///C:/Users/Dell/.gemini/antigravity-ide/brain/6391569c-a7dc-424b-9548-13e3a51dc0a3/walkthrough.md)**
* **[Implementation Plan](file:///C:/Users/Dell/.gemini/antigravity-ide/brain/6391569c-a7dc-424b-9548-13e3a51dc0a3/implementation_plan.md)**
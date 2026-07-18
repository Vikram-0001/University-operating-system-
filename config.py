import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Base paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_DIR = os.path.join(BASE_DIR, "db")

# Ingestion config
CHUNK_SIZE = 400  # Target tokens/words per chunk
CHUNK_OVERLAP = 50

# Vector DB & Models config
CHROMA_DB_DIR = os.path.join(DB_DIR, "chromadb")
BM25_INDEX_PATH = os.path.join(DB_DIR, "bm25_index.pkl")
HASHES_FILE_PATH = os.path.join(DB_DIR, "file_hashes.json")

EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
CROSS_ENCODER_MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"
GEMINI_MODEL_NAME = os.getenv("GEMINI_MODEL_NAME", "gemini-3.5-flash")

# Retrieval Weights
RRF_K = 60
VECTOR_WEIGHT = 0.7
BM25_WEIGHT = 0.3
CRAG_CONFIDENCE_THRESHOLD = 0.5  # Below this, fallback to Tavily Search

# API Keys & Secrets
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

# JWT configuration
JWT_SECRET = os.getenv("JWT_SECRET", "super_secret_campus_key_1234567890")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

# Redis configuration
REDIS_URL = os.getenv("REDIS_URL", None)
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", None)

# Upstash REST configuration
UPSTASH_REDIS_REST_URL = os.getenv("UPSTASH_REDIS_REST_URL", None)
UPSTASH_REDIS_REST_TOKEN = os.getenv("UPSTASH_REDIS_REST_TOKEN", None)

# Rate limiting
RATE_LIMIT_LIMIT = 20  # requests
RATE_LIMIT_PERIOD = 60  # seconds

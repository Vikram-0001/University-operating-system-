import os
import json
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from fastapi import HTTPException, status, Depends
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel

import config

# Directory for user store
USERS_DB_PATH = os.path.join(config.DB_DIR, "users.json")

# Cryptography context for password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# OAuth2 scheme
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

# Pydantic schemas for auth
class UserRegister(BaseModel):
    username: str
    password: str
    role: str  # student, faculty, admin
    branch: Optional[str] = "all"
    semester: Optional[str] = "all"
    interests: Optional[List[str]] = []
    cgpa: Optional[float] = 7.0
    backlogs: Optional[int] = 0

class UserLogin(BaseModel):
    username: str
    password: str

class UserInDB(BaseModel):
    username: str
    hashed_password: str
    role: str
    branch: str
    semester: str
    interests: List[str]
    cgpa: float
    backlogs: int

def load_users() -> Dict[str, Any]:
    """Loads users from the JSON database file."""
    if os.path.exists(USERS_DB_PATH):
        try:
            with open(USERS_DB_PATH, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_users(users: Dict[str, Any]):
    """Saves users to the JSON database file."""
    os.makedirs(os.path.dirname(USERS_DB_PATH), exist_ok=True)
    with open(USERS_DB_PATH, "w") as f:
        json.dump(users, f, indent=4)

# Create a default admin user if none exists
def initialize_default_admin():
    users = load_users()
    if "admin" not in users:
        admin_user = {
            "username": "admin",
            "hashed_password": pwd_context.hash("admin123"),
            "role": "admin",
            "branch": "all",
            "semester": "all",
            "interests": [],
            "cgpa": 10.0,
            "backlogs": 0
        }
        users["admin"] = admin_user
        save_users(users)
        print("Default admin user initialized (username: 'admin', password: 'admin123')")

# Initialize default admin
initialize_default_admin()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)
    return encoded_jwt

def get_current_user(token: str = Depends(oauth2_scheme)) -> Dict[str, Any]:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, config.JWT_SECRET, algorithms=[config.JWT_ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
        
    users = load_users()
    user = users.get(username)
    if user is None:
        raise credentials_exception
    return user

class RoleChecker:
    def __init__(self, allowed_roles: List[str]):
        self.allowed_roles = allowed_roles

    def __call__(self, current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if current_user.get("role") not in self.allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation not permitted. Required roles: {self.allowed_roles}"
            )
        return current_user

from fastapi import FastAPI, Depends, HTTPException
from pydantic import BaseModel
from passlib.context import CryptContext
from jose import jwt
import pymysql
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv
from transformers import pipeline

# Load environment variables
load_dotenv()

# --- App setup ---
app = FastAPI()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = "HS256"

# --- DB connection ---
conn = pymysql.connect(
    host=os.getenv("DB_HOST"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASS"),
    database=os.getenv("DB_NAME"),
    cursorclass=pymysql.cursors.DictCursor
)

# --- AI Pipeline ---
emotion_analyzer = pipeline("sentiment-analysis")

# --- Models ---
class User(BaseModel):
    username: str
    password: str

class HealthLog(BaseModel):
    heart_rate: int
    mood: str

# --- Utils ---
def hash_password(password: str):
    return pwd_context.hash(password)

def verify_password(password, hashed):
    return pwd_context.verify(password, hashed)

def create_token(username: str):
    return jwt.encode(
        {"sub": username, "exp": datetime.utcnow() + timedelta(hours=1)},
        SECRET_KEY,
        algorithm=ALGORITHM
    )

# --- Routes ---
@app.post("/register")
def register(user: User):
    with conn.cursor() as cur:
        try:
            cur.execute(
                "INSERT INTO users (username, password_hash) VALUES (%s, %s)",
                (user.username, hash_password(user.password))
            )
            conn.commit()
            return {"msg": "User registered"}
        except:
            raise HTTPException(status_code=400, detail="Username already exists")

@app.post("/login")
def login(user: User):
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE username=%s", (user.username,))
        result = cur.fetchone()
        if not result or not verify_password(user.password, result["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid credentials")

        token = create_token(user.username)
        return {"access_token": token}

@app.post("/healthlog")
def add_health_log(log: HealthLog, username: str):
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM users WHERE username=%s", (username,))
        user = cur.fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        cur.execute(
            "INSERT INTO health_logs (user_id, heart_rate, mood) VALUES (%s, %s, %s)",
            (user["id"], log.heart_rate, log.mood)
        )
        conn.commit()
        return {"msg": "Health log saved"}

@app.get("/healthlogs/{username}")
def get_health_logs(username: str):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT heart_rate, mood, created_at 
            FROM health_logs h
            JOIN users u ON h.user_id = u.id
            WHERE u.username = %s
            ORDER BY created_at DESC
        """, (username,))
        logs = cur.fetchall()
        return {"logs": logs}

@app.post("/analyze")
def analyze_text(text: str):
    result = emotion_analyzer(text)
    return {"analysis": result}

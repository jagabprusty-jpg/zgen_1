from contextlib import asynccontextmanager
import os
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from app import models  # noqa: F401 - ensures ORM models are registered before migration
from app.bot_engine import bot_scheduler, get_bot_stats
from app.database import get_db
from app.migrations import ensure_schema
from app.routers import auth, posts, users

os.makedirs("uploads", exist_ok=True)
os.makedirs("bot_photos", exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_schema()
    bot_scheduler.start()
    try:
        yield
    finally:
        bot_scheduler.stop()


app = FastAPI(title="Social Channel API", lifespan=lifespan)

default_origins = [
    "http://localhost:5173",
    "http://localhost:3000",
    "https://gzen-frontend-v1.onrender.com",
    "https://gzen-frontend-v1.vercel.app",
]
env_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
allow_origins = list(dict.fromkeys(default_origins + env_origins))

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
app.include_router(auth.router)
app.include_router(posts.router)
app.include_router(users.router)


@app.get("/")
def health_check():
    return {"status": "ok", "message": "API is running"}


@app.get("/bots/stats")
def bots_stats(db: Session = Depends(get_db)):
    return get_bot_stats(db)

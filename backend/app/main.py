
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.history import router as history_router
from app.routes.pull_requests import router as pull_request_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Load the AI model in the background as the server starts, so the first review
    # doesn't pay the ~40 s load time. The API is usable immediately either way.
    if os.getenv("PR_SENTINEL_WARMUP", "1") != "0":
        from ai_engine.model import warm_up
        threading.Thread(target=warm_up, name="model-warm-up", daemon=True).start()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="PR Sentinel API",
    description="AI-powered Pull Request Analysis System",
    version="1.0.0"
)


# The React dashboard runs on Vite's dev server (port 5173) and calls this API from the browser.
# Add more origins with PR_SENTINEL_CORS_ORIGINS="https://a.example,https://b.example".
_default_origins = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173"
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("PR_SENTINEL_CORS_ORIGINS", _default_origins).split(",") if o.strip()],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)

app.include_router(pull_request_router)
app.include_router(history_router)


@app.get("/")
def home():
    return {
        "message": "Welcome to PR Sentinel!",
        "status": "Backend is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "PR Sentinel"
    }

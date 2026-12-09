
from fastapi import FastAPI

from app.routes.pull_requests import router as pull_request_router


app = FastAPI(
    title="PR Sentinel API",
    description="AI-powered Pull Request Analysis System",
    version="1.0.0"
)


app.include_router(pull_request_router)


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

"""
Company Brain — FastAPI application entry point.

Start with:
    uvicorn app.main:app --reload --port 8000

API docs available at:
    http://localhost:8000/docs
"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)

app = FastAPI(
    title="Company Brain",
    description="Extracts company knowledge from GitHub PRs and serves it to AI agents.",
    version="0.1.0",
)

# Allow the React frontend (running on localhost:3000 in dev) to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount all v1 routes under /api/v1
app.include_router(api_router, prefix="/api/v1")


@app.get("/health")
async def health():
    """Quick liveness check."""
    return {"status": "ok", "service": "company-brain"}

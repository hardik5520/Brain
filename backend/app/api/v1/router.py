from fastapi import APIRouter
from app.api.v1.endpoints import knowledge, skills

api_router = APIRouter()

api_router.include_router(knowledge.router, prefix="/knowledge", tags=["knowledge"])
api_router.include_router(skills.router, prefix="/skills", tags=["skills"])

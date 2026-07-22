from fastapi import APIRouter

from app.api.v1.router import protected_router, public_router

api_router = APIRouter()
api_router.include_router(public_router)
api_router.include_router(protected_router)

from fastapi import APIRouter

from app.api.v1.browser_observations import (
    browser_admin_router,
    browser_device_router,
    browser_public_router,
)
from app.api.v1.router import protected_router, public_router

api_router = APIRouter()
api_router.include_router(public_router)
api_router.include_router(browser_public_router)
api_router.include_router(browser_device_router)
api_router.include_router(browser_admin_router)
api_router.include_router(protected_router)

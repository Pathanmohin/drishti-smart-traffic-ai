"""Version 1 API endpoints."""

from fastapi import APIRouter

from app.api.v1.admin import router as admin_router
from app.api.v1.auth import router as auth_router
from app.api.v1.cameras import router as cameras_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.evidence import router as evidence_router
from app.api.v1.health import router as health_router
from app.api.v1.mobile_scan import router as mobile_scan_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.public import router as public_router
from app.api.v1.reports import router as reports_router
from app.api.v1.users import router as users_router
from app.api.v1.vehicles import router as vehicles_router
from app.api.v1.violations import router as violations_router
from app.api.v1.watchlist import router as watchlist_router
from app.api.v1.ws import router as ws_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router, tags=["Health"])
api_v1_router.include_router(auth_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(cameras_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(vehicles_router)
api_v1_router.include_router(violations_router)
api_v1_router.include_router(evidence_router)
api_v1_router.include_router(mobile_scan_router)
api_v1_router.include_router(watchlist_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(reports_router)
api_v1_router.include_router(admin_router)
api_v1_router.include_router(public_router)
api_v1_router.include_router(ws_router)

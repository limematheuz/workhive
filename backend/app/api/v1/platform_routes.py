from fastapi import APIRouter

from app.api.v1.platform_team import router as team_router
from app.api.v1.platform_setup import router as setup_router


router = APIRouter()
router.include_router(team_router, prefix="/platform-team", tags=["platform-team"])
router.include_router(setup_router, prefix="/platform-setup", tags=["platform-setup"])

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import settings
from app.core.rate_limit import enforce_rate_limit
from app.schemas.platform_setup import (
    PlatformSetupRequest, PlatformSetupConfirmation, PlatformSetupLink,
    PlatformSetupStatus, PlatformSetupIdentity,
)
from app.services import platform_setup_service

router = APIRouter()


def limit_attempts(request: Request, scope: str, *, identity: str = "") -> None:
    enforce_rate_limit(request, scope, settings.REGISTER_RATE_LIMIT,
                       settings.AUTH_RATE_LIMIT_WINDOW_SECONDS, identity=identity)


@router.get("", response_model=PlatformSetupStatus)
def status(response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return {"available": platform_setup_service.available(db)}


@router.post("", status_code=202)
def request_verification(payload: PlatformSetupRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    limit_attempts(request, "platform-setup-email", identity=str(payload.email))
    platform_setup_service.request_verification(db, payload)
    response.headers["Cache-Control"] = "no-store"
    return {"sent": True}


@router.post("/verify-link", response_model=PlatformSetupIdentity)
def verify_link(payload: PlatformSetupLink, request: Request, response: Response, db: Session = Depends(get_db)):
    limit_attempts(request, "platform-setup-link")
    identity = platform_setup_service.verification_identity(db, payload.verification_token.get_secret_value())
    response.headers["Cache-Control"] = "no-store"
    return identity


@router.post("/confirm", status_code=201)
def confirm(payload: PlatformSetupConfirmation, request: Request, response: Response, db: Session = Depends(get_db)):
    limit_attempts(request, "platform-setup-confirm")
    platform_setup_service.confirm(db, payload)
    response.headers["Cache-Control"] = "no-store"
    return {"created": True}

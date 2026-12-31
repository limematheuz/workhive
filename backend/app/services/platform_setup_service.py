"""One-time platform enrollment with operator authorization and mailbox proof."""

from datetime import datetime, timezone
from secrets import compare_digest

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_password_hash
from app.core.platform_setup_tokens import issue_verification, verify_verification
from app.models.user import User
from app.repositories import platform_access, role as role_repo, user as user_repo
from app.schemas.platform_setup import PlatformSetupRequest, PlatformSetupConfirmation
from app.services.email_service.platform_setup import send_setup_verification


def available(db: Session) -> bool:
    return bool(settings.PLATFORM_SETUP_TOKEN) and not (
        platform_access.setup_completed(db) or platform_access.has_platform_superadmin(db)
    )


def require_available(db: Session) -> None:
    if not available(db):
        raise HTTPException(409, "La inicialización de la plataforma está cerrada.")


def require_new_email(db: Session, email: str) -> None:
    if user_repo.get_user_by_email(db, email):
        raise HTTPException(409, "Este correo ya está registrado.")


def request_verification(db: Session, payload: PlatformSetupRequest) -> None:
    require_available(db)
    if not compare_digest(
        payload.setup_token.get_secret_value().encode(), settings.PLATFORM_SETUP_TOKEN.encode()
    ):
        raise HTTPException(403, "La clave de inicialización no es válida.")
    email = str(payload.email).lower()
    require_new_email(db, email)
    token = issue_verification(email=email, full_name=payload.full_name)
    url = settings.FRONTEND_URL.rstrip("/") + "/platform-setup#token=" + token
    if not send_setup_verification(email, url):
        raise HTTPException(503, "No se pudo enviar la confirmación. Revisa el correo y vuelve a intentarlo.")


def verification_identity(db: Session, token: str) -> dict:
    require_available(db)
    return verify_verification(token)


def confirm(db: Session, payload: PlatformSetupConfirmation) -> None:
    identity = verification_identity(db, payload.verification_token.get_secret_value())
    email = identity["email"]
    role = role_repo.get_role_by_name(db, "superadmin")
    if role is None or not role.is_active:
        raise HTTPException(503, "La plataforma todavía no está preparada para el alta inicial.")
    require_new_email(db, email)
    password_hash = get_password_hash(payload.password.get_secret_value())
    try:
        # The singleton primary key serializes concurrent web and CLI enrollment.
        platform_access.claim_setup(db)
        db.add(User(
            email=email, full_name=identity["full_name"], hashed_password=password_hash,
            role_id=role.id, company_id=None, is_active=True,
            email_verified_at=datetime.now(timezone.utc),
        ))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "La inicialización ya se ha completado o el correo está registrado.") from None
    except Exception:
        db.rollback()
        raise

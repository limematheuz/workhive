"""Mailbox proof scoped exclusively to the one-time platform enrollment."""

from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe
from hmac import digest

import jwt
from jwt.exceptions import PyJWTError
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.config import settings
from app.schemas.platform_setup import PlatformSetupIdentity

AUDIENCE = "workhive-platform-setup"
ISSUER = "workhive"


def signing_key() -> bytes:
    # The operator key entered in the form must never be enough to forge mailbox proof.
    return digest(settings.SECRET_KEY.encode(),
                  b"workhive-platform-setup\0" + settings.PLATFORM_SETUP_TOKEN.encode(), "sha256")


def issue_verification(*, email: str, full_name: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"email": email, "full_name": full_name, "type": "platform_setup",
         "aud": AUDIENCE, "iss": ISSUER, "iat": now,
         "exp": now + timedelta(minutes=10), "jti": token_urlsafe(24)},
        signing_key(), algorithm="HS256",
    )


def verify_verification(token: str) -> dict:
    try:
        claims = jwt.decode(
            token, signing_key(), algorithms=["HS256"],
            audience=AUDIENCE, issuer=ISSUER,
            options={"require": ["exp", "iat", "jti", "email", "full_name", "type"]},
        )
        if claims["type"] != "platform_setup" or not claims["jti"]:
            raise ValueError("Wrong token purpose")
        return PlatformSetupIdentity.model_validate(claims).model_dump()
    except (PyJWTError, ValueError, ValidationError):
        raise HTTPException(400, "El enlace de confirmación no es válido o ha caducado. Solicita otro.") from None

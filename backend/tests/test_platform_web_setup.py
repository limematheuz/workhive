from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event, select, func
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, settings
from app.core.platform_setup_tokens import issue_verification, signing_key, AUDIENCE, ISSUER
from app.core.security import verify_password
from app.db.base import Base
from app.models.platform_setup import PlatformSetup
from app.models.role import Role
from app.models.user import User
from app.schemas.platform_setup import PlatformSetupConfirmation
from app.services import platform_setup_service
from app.services.email_service import transport
from credentials import TEST_SECRET as BASE_TEST_SECRET

TEST_SECRET = BASE_TEST_SECRET + "Owner"

PATH = "/api/v1/platform-setup"
TOKEN = "fixture-setup-0123456789-ABCDEFGHIJK"


@pytest.fixture(autouse=True)
def configured_setup(monkeypatch):
    monkeypatch.setattr(settings, "PLATFORM_SETUP_TOKEN", TOKEN)


@pytest.fixture()
def outbox(monkeypatch):
    messages = []
    def deliver(message):
        messages.append(message)
        return True
    monkeypatch.setattr(transport, "send_email", deliver)
    return messages


def request_payload(**changes):
    return {"email": "owner@example.com", "full_name": "Owner", "setup_token": TOKEN, **changes}


def confirmation(token=None, **changes):
    token = token or changes.pop("verification_token", None) or issue_verification(email="owner@example.com", full_name="Owner")
    return {"verification_token": token, "password": TEST_SECRET, **changes}


def emailed_token(outbox):
    text = outbox[-1].get_body(preferencelist=("plain",)).get_content()
    url = next(line for line in text.splitlines() if "/platform-setup#token=" in line)
    return parse_qs(urlsplit(url).fragment)["token"][0]


def test_setup_requires_mailbox_confirmation_then_closes_permanently(client, db, outbox):
    response = client.get(PATH)
    assert response.json() == {"available": True}
    assert response.headers["cache-control"] == "no-store"
    sent = client.post(PATH, json=request_payload())
    assert sent.status_code == 202, sent.text
    assert sent.json() == {"sent": True}
    assert len(outbox) == 1 and outbox[0]["To"] == "owner@example.com"
    assert TOKEN not in outbox[0].as_string()
    assert db.scalar(select(func.count()).select_from(User)) == 0
    assert db.get(PlatformSetup, 1) is None
    token = emailed_token(outbox)
    preview = client.post(PATH + "/verify-link", json={"verification_token": token})
    assert preview.status_code == 200 and preview.json() == {"email": "owner@example.com", "full_name": "Owner"}
    assert preview.headers["cache-control"] == "no-store"
    response = client.post(PATH + "/confirm", json=confirmation(token))
    assert response.status_code == 201, response.text
    user = db.scalar(select(User).where(User.email == "owner@example.com"))
    assert user.company_id is None and user.role.name == "superadmin" and user.is_active
    assert verify_password(TEST_SECRET, user.hashed_password)
    assert user.email_verified_at is not None
    assert db.get(PlatformSetup, 1) is not None
    assert client.get(PATH).json() == {"available": False}
    assert client.post(PATH + "/confirm", json=confirmation(token)).status_code == 409
    db.delete(user)
    db.commit()
    assert client.get(PATH).json() == {"available": False}
    assert client.post(PATH + "/confirm", json=confirmation(token)).status_code == 409


def test_setup_is_disabled_without_operator_secret(client, db, monkeypatch):
    monkeypatch.setattr(settings, "PLATFORM_SETUP_TOKEN", None)
    assert client.get(PATH).json() == {"available": False}
    assert client.post(PATH, json=request_payload()).status_code == 409
    assert client.post(PATH + "/confirm", json=confirmation(verification_token="untrusted")).status_code == 409
    assert db.get(PlatformSetup, 1) is None


def test_invalid_key_sends_no_email_and_leaves_initialization_open(client, db, outbox):
    assert client.post(PATH, json=request_payload(setup_token="incorrect")).status_code == 403
    assert not outbox
    assert db.scalar(select(func.count()).select_from(User)) == 0
    assert db.get(PlatformSetup, 1) is None
    assert client.get(PATH).json() == {"available": True}


def test_stale_session_cookie_cannot_replace_operator_or_mailbox_proof(client, outbox):
    client.cookies.set(settings.SESSION_COOKIE_NAME, "expired-session")
    assert client.post(PATH, json=request_payload(setup_token="incorrect")).status_code == 403
    assert client.post(PATH, json=request_payload()).status_code == 202
    assert client.post(PATH + "/confirm", json=confirmation(emailed_token(outbox))).status_code == 201


@pytest.mark.parametrize("changes", [{"email": "invalid"}, {"role_id": 1}, {"company_id": 1}, {"full_name": " "}, {"password": TEST_SECRET}])
def test_invalid_initial_input_cannot_send_or_create(client, db, outbox, changes):
    assert client.post(PATH, json=request_payload(**changes)).status_code == 422
    assert not outbox
    assert db.get(PlatformSetup, 1) is None


@pytest.mark.parametrize("changes", [{"password": "weak"}, {"password": BASE_TEST_SECRET}, {"password": "A1!" + "é" * 35}, {"email": "other@example.com"}, {"role_id": 1}, {"company_id": 1}])
def test_confirmation_validates_password_and_rejects_identity_overrides(client, db, changes):
    assert client.post(PATH + "/confirm", json=confirmation(**changes)).status_code == 422
    assert db.get(PlatformSetup, 1) is None


def test_existing_inactive_superadmin_closes_web_setup(client, db, outbox):
    db.add(User(email="old@example.com", full_name="Old", hashed_password="unused", role_id=4, is_active=False))
    db.commit()
    assert client.get(PATH).json() == {"available": False}
    assert client.post(PATH, json=request_payload()).status_code == 409
    assert not outbox


def test_setup_rate_limits_wrong_keys_and_confirmation_guesses(client):
    for _ in range(settings.REGISTER_RATE_LIMIT):
        assert client.post(PATH, json=request_payload(setup_token="incorrect")).status_code == 403
        assert client.post(PATH + "/confirm", json=confirmation(verification_token="incorrect")).status_code == 400
    assert client.post(PATH, json=request_payload()).status_code == 429
    assert client.post(PATH + "/confirm", json=confirmation()).status_code == 429


def test_setup_preserves_existing_nonplatform_identity(client, db, outbox):
    db.add(User(email="owner@example.com", hashed_password="unused", role_id=3))
    db.commit()
    assert client.post(PATH, json=request_payload()).status_code == 409
    assert client.post(PATH + "/confirm", json=confirmation()).status_code == 409
    assert db.scalar(select(User)).role_id == 3
    assert not outbox


def test_setup_requires_active_superadmin_role(client, db):
    db.get(Role, 4).is_active = False
    db.commit()
    assert client.post(PATH + "/confirm", json=confirmation()).status_code == 503
    assert db.get(PlatformSetup, 1) is None


def test_failed_account_insert_rolls_back_setup_marker(client, db, monkeypatch):
    original = db.commit
    def unavailable():
        raise RuntimeError("storage unavailable")
    monkeypatch.setattr(db, "commit", unavailable)
    with pytest.raises(RuntimeError, match="storage unavailable"):
        platform_setup_service.confirm(db, PlatformSetupConfirmation(**confirmation()))
    monkeypatch.setattr(db, "commit", original)
    assert db.get(PlatformSetup, 1) is None
    assert client.post(PATH + "/confirm", json=confirmation()).status_code == 201


def test_read_endpoints_stay_within_two_sql_statements(client, db):
    token = issue_verification(email="owner@example.com", full_name="Owner")
    def measured(call):
        statements = []
        def count(*args):
            statements.append(1)
        event.listen(db.get_bind(), "before_cursor_execute", count)
        try:
            assert call().status_code == 200
        finally:
            event.remove(db.get_bind(), "before_cursor_execute", count)
        assert len(statements) <= 2
    for size in (0, 10):
        db.add_all([User(email=f"member{i}@example.com", hashed_password="unused", role_id=3) for i in range(size)])
        db.commit()
        measured(lambda: client.get(PATH))
        measured(lambda: client.post(PATH + "/verify-link", json={"verification_token": token}))


def test_concurrent_confirmation_creates_exactly_one_owner(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'setup.db'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    with sessions.begin() as db:
        db.add(Role(id=4, name="superadmin", is_active=True))
    barrier = Barrier(2)
    def hash_at_once(_):
        barrier.wait(timeout=10)
        return "unused"
    monkeypatch.setattr(platform_setup_service, "get_password_hash", hash_at_once)
    def enroll(index):
        token = issue_verification(email=f"owner{index}@example.com", full_name="Owner")
        with sessions() as db:
            try:
                platform_setup_service.confirm(db, PlatformSetupConfirmation(**confirmation(token)))
                return 201
            except HTTPException as error:
                return error.status_code
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(enroll, range(2))) == [201, 409]
        with sessions() as db:
            assert db.scalar(select(func.count()).select_from(User)) == 1
            assert db.scalar(select(func.count()).select_from(PlatformSetup)) == 1
    finally:
        engine.dispose()


@pytest.mark.parametrize("value", ["short", "a" * 64, "replace-with-a-random-secret-of-at-least-32-characters"])
def test_setup_key_rejects_placeholder_configuration(value):
    with pytest.raises(ValueError):
        Settings(DATABASE_URL="sqlite://", SECRET_KEY="unit", PLATFORM_SETUP_TOKEN=value, _env_file=None)


@pytest.mark.parametrize("change", ["expired", "audience", "purpose", "issuer", "signature", "missing_email"])
def test_verification_rejects_untrusted_expired_or_wrong_purpose_links(client, db, change):
    now = datetime.now(timezone.utc)
    claims = {"email": "owner@example.com", "full_name": "Owner", "type": "platform_setup", "aud": AUDIENCE,
              "iss": ISSUER, "iat": now - timedelta(minutes=20), "exp": now + timedelta(minutes=10), "jti": "fixture"}
    key = signing_key()
    if change == "expired": claims["exp"] = now - timedelta(minutes=1)
    elif change == "audience": claims["aud"] = "session"
    elif change == "purpose": claims["type"] = "password_reset"
    elif change == "issuer": claims["iss"] = "untrusted"
    elif change == "signature": key = "different-fixture-signing-key-0123456789"
    elif change == "missing_email": del claims["email"]
    token = jwt.encode(claims, key, algorithm="HS256")
    assert client.post(PATH + "/verify-link", json={"verification_token": token}).status_code == 400
    assert client.post(PATH + "/confirm", json=confirmation(token)).status_code == 400
    assert db.get(PlatformSetup, 1) is None


def test_mailbox_proof_is_not_a_login_token_and_key_rotation_invalidates_it(client, monkeypatch):
    token = issue_verification(email="owner@example.com", full_name="Owner")
    assert client.get("/api/v1/users/me", headers={"Authorization": "Bearer " + token}).status_code == 401
    monkeypatch.setattr(settings, "PLATFORM_SETUP_TOKEN", TOKEN + "rotated")
    assert client.post(PATH + "/confirm", json=confirmation(token)).status_code == 400


def test_mail_delivery_failure_keeps_setup_available_without_creating_user(client, db, monkeypatch):
    monkeypatch.setattr(transport, "send_email", lambda message: False)
    assert client.post(PATH, json=request_payload()).status_code == 503
    assert db.scalar(select(func.count()).select_from(User)) == 0
    assert db.get(PlatformSetup, 1) is None
    assert client.get(PATH).json() == {"available": True}


@pytest.mark.parametrize("setting", ["EMAIL_ENABLED", "SMTP_HOST"])
def test_missing_mail_configuration_cannot_create_account(client, db, monkeypatch, outbox, setting):
    monkeypatch.setattr(settings, setting, False if setting == "EMAIL_ENABLED" else None)
    assert client.post(PATH, json=request_payload()).status_code == 503
    assert not outbox
    assert db.get(PlatformSetup, 1) is None


def test_mail_transport_exception_fails_closed(client, db, monkeypatch):
    from smtplib import SMTPException
    def unavailable(message):
        raise SMTPException("fixture delivery unavailable")
    monkeypatch.setattr(transport, "send_email", unavailable)
    assert client.post(PATH, json=request_payload()).status_code == 503
    assert db.get(PlatformSetup, 1) is None


def test_operator_key_alone_cannot_forge_mailbox_confirmation(client, db):
    now = datetime.now(timezone.utc)
    token = jwt.encode({"email": "owner@example.com", "full_name": "Owner", "type": "platform_setup",
                        "aud": AUDIENCE, "iss": ISSUER, "iat": now,
                        "exp": now + timedelta(minutes=10), "jti": "fixture"}, TOKEN, algorithm="HS256")
    assert client.post(PATH + "/confirm", json=confirmation(token)).status_code == 400
    assert db.get(PlatformSetup, 1) is None

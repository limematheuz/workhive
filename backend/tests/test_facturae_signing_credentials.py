import base64
import json
from pathlib import Path

import pytest

from app.core.config import settings
from app.services import facturae_signing_credentials_service as credentials_service
from credentials import TEST_SECRET
from tests.private_file_assertions import assert_owner_only


@pytest.fixture
def secret_file(tmp_path, monkeypatch):
    path = tmp_path / "signer.json"
    monkeypatch.setattr(settings, "FACTURAE_CERTIFICATE_SECRET_FILE", str(path))
    return path


def test_missing_secret_fails_closed(secret_file):
    with pytest.raises(credentials_service.FacturaeSigningCredentialsError, match="cannot be loaded"):
        with credentials_service.facturae_signing_credentials():
            pytest.fail("Missing secret must prevent signing")


def test_facturae_signing_reads_a_json_secret_into_a_short_lived_private_file(
    monkeypatch, secret_file,
):
    certificate = b"test-pkcs12-bytes"
    secret_file.write_text(
        json.dumps(
            {
                "pkcs12_base64": base64.b64encode(certificate).decode("ascii"),
                "password": TEST_SECRET,
            }
        )
    )
    monkeypatch.setattr(settings, "FACTURAE_CERTIFICATE_PATH", None)
    monkeypatch.setattr(settings, "FACTURAE_CERTIFICATE_PASSWORD", None)

    assert credentials_service.signing_certificate_is_configured() is True
    with credentials_service.facturae_signing_credentials() as (path, password):
        temporary = Path(path)
        assert password == TEST_SECRET
        assert temporary.read_bytes() == certificate
        assert_owner_only(temporary)

    assert not temporary.exists()
    assert secret_file.is_file()


def test_facturae_signing_rejects_an_invalid_secret_without_exposing_it(secret_file):
    secret_file.write_text(json.dumps({"pkcs12_base64": "not base64", "password": ""}))

    with pytest.raises(credentials_service.FacturaeSigningCredentialsError) as error:
        with credentials_service.facturae_signing_credentials():
            pass

    assert str(error.value) == "Facturae signing secret has an invalid format"


def test_facturae_signing_keeps_the_existing_filesystem_source_as_fallback(
    tmp_path, monkeypatch
):
    certificate = tmp_path / "facturae.p12"
    certificate.write_bytes(b"existing-test-certificate")
    monkeypatch.setattr(settings, "FACTURAE_CERTIFICATE_SECRET_FILE", None)
    monkeypatch.setattr(settings, "FACTURAE_CERTIFICATE_PATH", str(certificate))
    monkeypatch.setattr(settings, "FACTURAE_CERTIFICATE_PASSWORD", TEST_SECRET)

    assert credentials_service.signing_certificate_is_configured() is True
    with credentials_service.facturae_signing_credentials() as (path, password):
        assert path == str(certificate)
        assert password == TEST_SECRET


def test_facturae_signing_never_writes_a_secret_when_private_permissions_fail(monkeypatch, secret_file):
    certificate = b"private-certificate-bytes"
    secret_file.write_text(json.dumps({"pkcs12_base64": base64.b64encode(certificate).decode("ascii"), "password": TEST_SECRET}))
    created = []

    def denied(path):
        created.append(path)
        assert path.read_bytes() == b""
        raise OSError("ACL operation unavailable")

    monkeypatch.setattr(credentials_service, "restrict_to_owner", denied)
    with pytest.raises(credentials_service.FacturaeSigningCredentialsError, match="cannot be protected"):
        with credentials_service.facturae_signing_credentials():
            pytest.fail("Unprotected signing material must never be yielded")
    assert created and all(not path.exists() for path in created)

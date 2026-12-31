from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

from app.schemas.user import validate_user_password


class PlatformSetupStatus(BaseModel):
    available: bool


class PlatformSetupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(min_length=1, max_length=100)
    setup_token: SecretStr = Field(max_length=256)

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Full name is required")
        return value.strip()


class PlatformSetupLink(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verification_token: SecretStr = Field(max_length=4096)


class PlatformSetupConfirmation(PlatformSetupLink):
    password: SecretStr

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()
        validate_user_password(password)
        if len(password) < 12:
            raise ValueError("Platform owner password must contain at least 12 characters")
        return value


class PlatformSetupIdentity(BaseModel):
    email: EmailStr
    full_name: str

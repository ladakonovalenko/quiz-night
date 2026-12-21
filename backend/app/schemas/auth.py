from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, EmailStr, Field

from app.schemas.common import ApiModel, DisplayName
from app.security import BCRYPT_MAX_BYTES

PASSWORD_MIN_LENGTH = 8


def check_password_bytes(value: str) -> str:
    # Cyrillic letters take 2 bytes in UTF-8, so 72 bytes can be just 36 letters.
    if len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValueError(f"Password must be at most {BCRYPT_MAX_BYTES} bytes in UTF-8")
    return value


NewPassword = Annotated[
    str, Field(min_length=PASSWORD_MIN_LENGTH), AfterValidator(check_password_bytes)
]


class RegisterRequest(ApiModel):
    email: EmailStr
    password: NewPassword
    display_name: DisplayName


class LoginRequest(ApiModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class HostOut(ApiModel):
    id: int
    email: str
    display_name: str
    created_at: datetime


class TokenResponse(ApiModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    host: HostOut

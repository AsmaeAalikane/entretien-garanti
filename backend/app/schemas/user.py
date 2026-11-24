from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str | None = None

    @field_validator("password")
    @classmethod
    def password_max_72_bytes(cls, v: str) -> str:
        # bcrypt ne gère que 72 octets au maximum
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Le mot de passe est trop long (72 octets maximum)")
        return v


class UserOut(BaseModel):
    id: int
    email: EmailStr
    full_name: str | None = None
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
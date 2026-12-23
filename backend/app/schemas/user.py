from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.utils.password_policy import validate_password_length


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=72)

    _password_bytes = field_validator("password")(validate_password_length)

    @field_validator("username", "email", mode="before")
    @classmethod
    def strip_text(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, v):
        return v.lower()


class UserResponse(BaseModel):
    id: int
    username: str
    email: EmailStr

    model_config = ConfigDict(from_attributes=True)


class ChangePassword(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=72)

    _new_password_bytes = field_validator("new_password")(validate_password_length)

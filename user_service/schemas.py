from pydantic import BaseModel, ConfigDict, Field
class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
class LoginIn(BaseModel):
    username: str
    password: str
class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    username: str
    role: str
class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int

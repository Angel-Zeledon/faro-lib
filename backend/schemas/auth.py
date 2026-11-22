from pydantic import BaseModel, EmailStr, Field
from typing import Optional

# E.164 with country code, e.g. +50688887777 — same rule PATCH /users/me applies.
E164_PATTERN = r"\+[1-9]\d{7,14}"


class SignupRequest(BaseModel):
    email: EmailStr
    password: str
    tenant_name: str = Field(max_length=200)
    full_name: Optional[str] = Field(default=None, max_length=120)
    # Required since PENDIENTES #1: purchase orders are delivered to the
    # buyer's own WhatsApp for them to forward to their supplier.
    whatsapp_number: str = Field(pattern=E164_PATTERN)
    # The "I accept the Terms and the Privacy Policy" box. Optional rather than
    # required so that a missing, null or false box is the endpoint's own 400
    # `terms_not_accepted`, which the form can name, instead of a generic 422
    # field error. Only `true` creates an account.
    accept_terms: Optional[bool] = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class MfaVerifyRequest(BaseModel):
    """The second step of a password login: the challenge token the first step
    returned, and an authenticator code or a recovery code."""
    mfa_token: str = Field(min_length=1, max_length=256)
    code: str = Field(min_length=1, max_length=64)


class RefreshRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordVerifyRequest(BaseModel):
    email: EmailStr
    code: str


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str


class VerifyEmailRequest(BaseModel):
    token: str


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class InviteUserRequest(BaseModel):
    email: EmailStr
    role: str = "analyst"
    full_name: Optional[str] = Field(default=None, max_length=120)


# ── Admin user management ─────────────────────────────────────────────────

class CreateUserRequest(BaseModel):
    email: EmailStr
    role: str = "analyst"
    full_name: Optional[str] = Field(default=None, max_length=120)


class UpdateUserRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=120)
    role: Optional[str] = None
    email: Optional[EmailStr] = None


class UpdateUserStatusRequest(BaseModel):
    status: str


class UpdatePermissionsRequest(BaseModel):
    permissions: list[str]

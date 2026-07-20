from __future__ import annotations

import os
from typing import Optional
import jwt
from fastapi import Header, HTTPException


class TokenUser:
    def __init__(self, sub: str, email: str, name: str):
        self.id = sub
        self.email = email
        self.name = name

    def __repr__(self) -> str:
        return f"TokenUser(id={self.id!r}, email={self.email!r}, name={self.name!r})"


def get_current_user(
    authorization: Optional[str] = Header(default=None, alias="Authorization")
) -> TokenUser:
    """
    FastAPI dependency to authenticate requests via JWT.
    Extracts Bearer token from 'Authorization' header and returns TokenUser.
    Raises HTTP 401 if missing or invalid.
    """
    if not authorization:
        raise HTTPException(status_code=401, detail="Encabezado de autorización requerido (Authorization header missing)")

    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Formato de token inválido. Use: Bearer <token>")

    token = authorization.split(" ", 1)[1].strip()

    jwt_secret = os.environ.get(
        "JWT_SECRET_KEY",
        "django-insecure-s8=7mwzj81$2ss_ybi3bwb-*x6vep80_)e5eu@!8z9x%b$@qs2"
    )
    jwt_algorithm = os.environ.get("JWT_ALGORITHM", "HS256")

    try:
        payload = jwt.decode(token, jwt_secret, algorithms=[jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="El token ha expirado (Token expired)")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail=f"Token inválido: {exc}")

    return TokenUser(
        sub=str(payload.get("sub", "")),
        email=str(payload.get("email", "")),
        name=str(payload.get("name", "")),
    )

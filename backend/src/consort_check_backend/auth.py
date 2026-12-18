"""Password hashing, bearer tokens and FastAPI auth dependencies.

Passwords are hashed with scrypt (stdlib, memory-hard) and a per-user salt.
Tokens are random opaque strings; only their SHA-256 is stored, so a leaked
store dump can't be replayed. Tokens expire after `TOKEN_TTL` and can be revoked.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .models import User
from .store import Store, now

TOKEN_TTL = timedelta(hours=24)

# scrypt parameters (n=2**14, r=8, p=1 ≈ 16 MB, OWASP minimum).
_N, _R, _P, _DKLEN = 2**14, 8, 1, 32


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=_DKLEN)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algo, n, r, p, salt, expected = encoded.split("$")
        if algo != "scrypt":
            return False
        dk = hashlib.scrypt(
            password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
            dklen=len(base64.b64decode(expected)),
        )
    except ValueError:
        return False
    return hmac.compare_digest(dk, base64.b64decode(expected))


# Used to equalise timing when the email doesn't exist.
_DUMMY_HASH = hash_password(secrets.token_hex(8))


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(store: Store, user_id: str) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    expires_at = now() + TOKEN_TTL
    store.add_token(hash_token(token), user_id, expires_at)
    return token, expires_at


def authenticate(store: Store, email: str, password: str) -> User | None:
    su = store.find_user_by_email(email)
    if su is None:
        verify_password(password, _DUMMY_HASH)
        return None
    return su.user if verify_password(password, su.password_hash) else None


# ---------- dependencies ----------

bearer_scheme = HTTPBearer(auto_error=False, description="Token from POST /api/auth/login")


def get_store(request: Request) -> Store:
    return request.app.state.store


StoreDep = Annotated[Store, Depends(get_store)]

_UNAUTHORIZED = {"WWW-Authenticate": "Bearer"}


def optional_user(
    store: StoreDep,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User | None:
    """The signed-in user, or None when no token is sent.

    A token that is sent but invalid or expired is an error rather than being
    silently treated as anonymous, so clients notice they've been signed out.
    """
    if creds is None:
        return None
    user = store.user_for_token(hash_token(creds.credentials))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your session has expired. Please sign in again.", _UNAUTHORIZED)
    return user


def require_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in to continue.", _UNAUTHORIZED)
    return user


OptionalUser = Annotated[User | None, Depends(optional_user)]
CurrentUser = Annotated[User, Depends(require_user)]

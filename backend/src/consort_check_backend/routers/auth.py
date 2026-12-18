from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials

from ..auth import CurrentUser, StoreDep, authenticate, bearer_scheme, hash_password, hash_token, issue_token
from ..models import LoginRequest, RegisterRequest, TokenResponse, User

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _token_response(store, user: User) -> TokenResponse:
    token, expires_at = issue_token(store, user.id)
    return TokenResponse(access_token=token, expires_at=expires_at, user=user)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED, operation_id="register")
def register(body: RegisterRequest, store: StoreDep) -> TokenResponse:
    try:
        user = store.add_user(body.email, hash_password(body.password), body.name)
    except ValueError:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists.") from None
    return _token_response(store, user)


@router.post("/login", response_model=TokenResponse, operation_id="login")
def login(body: LoginRequest, store: StoreDep) -> TokenResponse:
    user = authenticate(store, body.email, body.password)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password.")
    return _token_response(store, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, operation_id="logout")
def logout(
    _user: CurrentUser,
    store: StoreDep,
    creds: Annotated[HTTPAuthorizationCredentials, Depends(bearer_scheme)],
) -> Response:
    store.revoke_token(hash_token(creds.credentials))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=User, operation_id="me")
def me(user: CurrentUser) -> User:
    return user

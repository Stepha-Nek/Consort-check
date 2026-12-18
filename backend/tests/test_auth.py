from datetime import timedelta

from consort_check_backend.auth import hash_password, hash_token, verify_password
from consort_check_backend.db import TokenRow
from consort_check_backend.store import DEMO_EMAIL, now

from .conftest import bearer


def test_password_hashing_roundtrip():
    h = hash_password("correct horse")
    assert h.startswith("scrypt$")
    assert "correct horse" not in h
    assert verify_password("correct horse", h)
    assert not verify_password("wrong", h)
    assert hash_password("same") != hash_password("same")  # salted


def test_verify_rejects_malformed_hash():
    assert not verify_password("x", "not-a-hash")
    assert not verify_password("x", "bcrypt$1$2$3$aa$bb")


def test_register_then_me(client):
    r = client.post("/api/auth/register", json={"email": "New@Example.com", "password": "s3cret-pass", "name": "Ada"})
    assert r.status_code == 201
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "new@example.com"
    me = client.get("/api/auth/me", headers=bearer(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["name"] == "Ada"


def test_register_duplicate_email(client):
    r = client.post("/api/auth/register", json={"email": DEMO_EMAIL.upper(), "password": "another-pass"})
    assert r.status_code == 409
    assert r.json()["detail"] == "An account with this email already exists."


def test_register_validation_is_readable(client):
    r = client.post("/api/auth/register", json={"email": "nope", "password": "short"})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, str)
    assert "email" in detail and "password" in detail


def test_passwords_are_stored_hashed(client, store):
    client.post("/api/auth/register", json={"email": "h@example.com", "password": "plaintext-pw"})
    su = store.find_user_by_email("h@example.com")
    assert su.password_hash != "plaintext-pw"
    assert verify_password("plaintext-pw", su.password_hash)


def _token_row(store, token_hash):
    with store.session() as s:
        return s.get(TokenRow, token_hash)


def test_tokens_are_stored_hashed(client, store, demo_token):
    assert _token_row(store, demo_token) is None
    assert _token_row(store, hash_token(demo_token)) is not None


def test_login_wrong_password(client):
    r = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": "wrong"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Incorrect email or password."


def test_login_unknown_email(client):
    r = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "whatever1"})
    assert r.status_code == 401


def test_me_requires_token(client):
    r = client.get("/api/auth/me")
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


def test_invalid_token_rejected(client):
    r = client.get("/api/auth/me", headers=bearer("garbage"))
    assert r.status_code == 401
    assert "expired" in r.json()["detail"]


def test_expired_token_rejected(client, store, demo_token):
    with store.session() as s:
        s.get(TokenRow, hash_token(demo_token)).expires_at = now() - timedelta(seconds=1)
    assert client.get("/api/auth/me", headers=bearer(demo_token)).status_code == 401
    assert _token_row(store, hash_token(demo_token)) is None


def test_logout_revokes_token(client, demo_token):
    assert client.post("/api/auth/logout", headers=bearer(demo_token)).status_code == 204
    assert client.get("/api/auth/me", headers=bearer(demo_token)).status_code == 401


def test_invalid_token_on_public_endpoint_is_rejected(client):
    # Sending a bad token is an error even where auth is optional.
    assert client.get("/api/checks/demo", headers=bearer("garbage")).status_code == 401

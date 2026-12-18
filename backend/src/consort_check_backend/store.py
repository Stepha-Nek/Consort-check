"""Persistence for users, tokens and checks, backed by SQLAlchemy.

The store hands out plain pydantic snapshots (`User`, `StoredCheck`), never ORM
objects, so callers can't accidentally hold a session open or mutate rows
outside a transaction. Every method runs in its own short transaction.
`seed()` adds the demo data, skipping anything that already exists.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Engine, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from .db import CheckRow, TokenRow, UserRow
from .models import Check, CheckDocument, ChecklistCode, CheckSummary, ItemResult, User, UserOverride

RETENTION = timedelta(hours=24)


def now() -> datetime:
    return datetime.now(UTC)


def summarise(results: list[ItemResult]) -> CheckSummary:
    s = CheckSummary(total=len(results))
    for r in results:
        key = r.user_override or r.status
        setattr(s, key, getattr(s, key) + 1)
    return s


@dataclass
class StoredUser:
    user: User
    password_hash: str


@dataclass
class StoredCheck:
    check: Check
    owner_id: str | None = None
    document: CheckDocument | None = None


def _user(row: UserRow) -> User:
    return User(id=row.id, email=row.email, name=row.name, created_at=row.created_at)


def _results(row: CheckRow) -> list[ItemResult]:
    return [ItemResult.model_validate(r) for r in row.results or []]


def _stored_check(row: CheckRow) -> StoredCheck:
    results = _results(row)
    check = Check(
        check_id=row.check_id,
        checklist_code=row.checklist_code,  # type: ignore[arg-type]
        filename=row.filename,
        status=row.status,  # type: ignore[arg-type]
        error=row.error,
        created_at=row.created_at,
        delete_after=row.delete_after,
        summary=summarise(results) if row.status == "done" else None,
        results=results,
    )
    document = CheckDocument.model_validate(row.document) if row.document is not None else None
    return StoredCheck(check=check, owner_id=row.owner_id, document=document)


class Store:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self._sessions = sessionmaker(engine, expire_on_commit=False)

    @contextmanager
    def session(self) -> Iterator[Session]:
        """A session in a transaction: committed on success, rolled back on error."""
        with self._sessions.begin() as s:
            yield s

    # ---------- users ----------

    def add_user(self, email: str, password_hash: str, name: str | None) -> User:
        row = UserRow(id=secrets.token_hex(8), email=email.lower(), name=name, password_hash=password_hash, created_at=now())
        try:
            with self.session() as s:
                s.add(row)
        except IntegrityError:
            raise ValueError("email taken") from None
        return _user(row)

    def find_user_by_email(self, email: str) -> StoredUser | None:
        with self.session() as s:
            row = s.scalar(select(UserRow).where(UserRow.email == email.lower()))
            return StoredUser(_user(row), row.password_hash) if row else None

    # ---------- tokens ----------

    def add_token(self, token_hash: str, user_id: str, expires_at: datetime) -> None:
        with self.session() as s:
            s.add(TokenRow(token_hash=token_hash, user_id=user_id, expires_at=expires_at))

    def user_for_token(self, token_hash: str) -> User | None:
        with self.session() as s:
            token = s.get(TokenRow, token_hash)
            if token is None:
                return None
            if token.expires_at <= now():
                s.delete(token)
                return None
            user = s.get(UserRow, token.user_id)
            return _user(user) if user else None

    def revoke_token(self, token_hash: str) -> None:
        with self.session() as s:
            s.execute(delete(TokenRow).where(TokenRow.token_hash == token_hash))

    # ---------- checks ----------

    def create_check(
        self,
        checklist_code: ChecklistCode,
        filename: str,
        owner_id: str | None,
        *,
        check_id: str | None = None,
        created_at: datetime | None = None,
    ) -> StoredCheck:
        created = created_at or now()
        row = CheckRow(
            check_id=check_id or secrets.token_urlsafe(12), owner_id=owner_id, checklist_code=checklist_code,
            filename=filename, status="queued", error=None, created_at=created, delete_after=created + RETENTION,
            results=[], document=None,
        )
        with self.session() as s:
            s.add(row)
        return _stored_check(row)

    def get_check(self, check_id: str) -> StoredCheck | None:
        self.purge_expired()
        with self.session() as s:
            row = s.get(CheckRow, check_id)
            return _stored_check(row) if row else None

    def delete_check(self, check_id: str) -> bool:
        with self.session() as s:
            return s.execute(delete(CheckRow).where(CheckRow.check_id == check_id)).rowcount > 0

    def checks_for_user(self, user_id: str) -> list[StoredCheck]:
        self.purge_expired()
        with self.session() as s:
            rows = s.scalars(select(CheckRow).where(CheckRow.owner_id == user_id).order_by(CheckRow.created_at.desc()))
            return [_stored_check(r) for r in rows]

    def purge_expired(self) -> None:
        with self.session() as s:
            s.execute(delete(CheckRow).where(CheckRow.delete_after <= now()))

    def update_check(
        self,
        check_id: str,
        *,
        status: str | None = None,
        error: str | None = None,
        results: list[ItemResult] | None = None,
        document: CheckDocument | None = None,
        delete_after: datetime | None = None,
    ) -> StoredCheck | None:
        """Apply changes to a stored check (if it still exists). `None` means "leave unchanged"."""
        changes: dict[str, Any] = {
            "status": status,
            "error": error,
            "results": [r.model_dump(mode="json") for r in results] if results is not None else None,
            "document": document.model_dump(mode="json") if document is not None else None,
            "delete_after": delete_after,
        }
        with self.session() as s:
            row = s.get(CheckRow, check_id, with_for_update=True)
            if row is None:
                return None
            for key, value in changes.items():
                if value is not None:
                    setattr(row, key, value)
            s.flush()
            return _stored_check(row)

    def update_item(
        self, check_id: str, item_id: str, user_override: UserOverride, user_location: str | None
    ) -> ItemResult | None:
        """Set the user's override on one item result. None if the check or item doesn't exist."""
        with self.session() as s:
            # Row lock (a no-op on SQLite, which serialises writers anyway) so
            # concurrent edits to different items of one check don't clobber each other.
            row = s.get(CheckRow, check_id, with_for_update=True)
            if row is None:
                return None
            results = _results(row)
            result = next((r for r in results if r.item_id == item_id), None)
            if result is None:
                return None
            result.user_override = user_override
            result.user_location = user_location
            row.results = [r.model_dump(mode="json") for r in results]
            return result


# ---------- seeding ----------

DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "demo-password"


def seed(store: Store) -> None:
    """Add the demo user and demo checks. Safe to run on every start-up:
    existing records are left alone, and expired demo checks are re-created."""
    from .auth import hash_password
    from .seed import build_demo_document, build_demo_results

    existing = store.find_user_by_email(DEMO_EMAIL)
    demo_user = existing.user if existing else store.add_user(DEMO_EMAIL, hash_password(DEMO_PASSWORD), "Demo User")
    doc = build_demo_document()
    t = now()

    def missing(check_id: str) -> bool:
        return store.get_check(check_id) is None

    # Anonymous checks (reachable by id alone), mirroring the frontend mock.
    if missing("demo"):
        store.create_check("consort-2025", "telephone-coaching-rct.docx", None, check_id="demo", created_at=t - timedelta(hours=2))
        store.update_check("demo", status="done", document=doc, results=build_demo_results("consort-2025", doc))

    if missing("demo-error"):
        store.create_check("consort-2010", "scanned-manuscript.pdf", None, check_id="demo-error", created_at=t - timedelta(minutes=1))
        store.update_check("demo-error", status="error", error="Could not extract text — is this a scanned PDF?")

    # A check owned by the demo user: needs the user's bearer token.
    if missing("demo-private"):
        store.create_check(
            "consort-2010", "telephone-coaching-rct.pdf", demo_user.id, check_id="demo-private", created_at=t - timedelta(hours=1)
        )
        results = build_demo_results("consort-2010", doc)
        results[2].user_override = "reported"
        results[2].user_location = "Methods, p.3, ‘Trial design’"
        store.update_check("demo-private", status="done", document=doc, results=results)

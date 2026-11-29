"""Thread-safe in-memory store for users, tokens and checks.

Everything is lost on restart. `seed()` fills a fresh store with demo data.
"""

from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from .models import Check, CheckDocument, ChecklistCode, CheckSummary, ItemResult, User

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
class StoredToken:
    user_id: str
    expires_at: datetime


@dataclass
class StoredCheck:
    check: Check
    owner_id: str | None = None
    document: CheckDocument | None = None


@dataclass
class Store:
    users: dict[str, StoredUser] = field(default_factory=dict)  # keyed by user id
    tokens: dict[str, StoredToken] = field(default_factory=dict)  # keyed by sha256(token)
    checks: dict[str, StoredCheck] = field(default_factory=dict)
    lock: threading.RLock = field(default_factory=threading.RLock)

    # ---------- users ----------

    def add_user(self, email: str, password_hash: str, name: str | None) -> User:
        with self.lock:
            if self.find_user_by_email(email):
                raise ValueError("email taken")
            user = User(id=secrets.token_hex(8), email=email.lower(), name=name, created_at=now())
            self.users[user.id] = StoredUser(user, password_hash)
            return user

    def find_user_by_email(self, email: str) -> StoredUser | None:
        email = email.lower()
        with self.lock:
            return next((u for u in self.users.values() if u.user.email == email), None)

    # ---------- tokens ----------

    def add_token(self, token_hash: str, user_id: str, expires_at: datetime) -> None:
        with self.lock:
            self.tokens[token_hash] = StoredToken(user_id, expires_at)

    def user_for_token(self, token_hash: str) -> User | None:
        with self.lock:
            t = self.tokens.get(token_hash)
            if t is None:
                return None
            if t.expires_at <= now():
                del self.tokens[token_hash]
                return None
            u = self.users.get(t.user_id)
            return u.user if u else None

    def revoke_token(self, token_hash: str) -> None:
        with self.lock:
            self.tokens.pop(token_hash, None)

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
        cid = check_id or secrets.token_urlsafe(12)
        check = Check(
            check_id=cid, checklist_code=checklist_code, filename=filename, status="queued", error=None,
            created_at=created, delete_after=created + RETENTION, summary=None, results=[],
        )
        sc = StoredCheck(check=check, owner_id=owner_id)
        with self.lock:
            self.checks[cid] = sc
        return sc

    def get_check(self, check_id: str) -> StoredCheck | None:
        with self.lock:
            self.purge_expired()
            return self.checks.get(check_id)

    def delete_check(self, check_id: str) -> bool:
        with self.lock:
            return self.checks.pop(check_id, None) is not None

    def checks_for_user(self, user_id: str) -> list[StoredCheck]:
        with self.lock:
            self.purge_expired()
            items = [c for c in self.checks.values() if c.owner_id == user_id]
        return sorted(items, key=lambda c: c.check.created_at, reverse=True)

    def purge_expired(self) -> None:
        t = now()
        with self.lock:
            for cid in [cid for cid, c in self.checks.items() if c.check.delete_after <= t]:
                del self.checks[cid]

    def update_check(self, check_id: str, **changes) -> StoredCheck | None:
        """Apply attribute changes to a stored check (if it still exists)."""
        with self.lock:
            sc = self.checks.get(check_id)
            if sc is None:
                return None
            for key, value in changes.items():
                if key == "document":
                    sc.document = value
                else:
                    setattr(sc.check, key, value)
            return sc


# ---------- seeding ----------

DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "demo-password"


def seed(store: Store) -> None:
    from .auth import hash_password
    from .seed import build_demo_document, build_demo_results

    demo_user = store.add_user(DEMO_EMAIL, hash_password(DEMO_PASSWORD), "Demo User")
    doc = build_demo_document()
    t = now()

    # Anonymous checks (reachable by id alone), mirroring the frontend mock.
    done = store.create_check("consort-2025", "telephone-coaching-rct.docx", None, check_id="demo", created_at=t - timedelta(hours=2))
    done.document = doc
    done.check.results = build_demo_results("consort-2025", doc)
    done.check.status = "done"
    done.check.summary = summarise(done.check.results)

    err = store.create_check("consort-2010", "scanned-manuscript.pdf", None, check_id="demo-error", created_at=t - timedelta(minutes=1))
    err.check.status = "error"
    err.check.error = "Could not extract text — is this a scanned PDF?"

    # A check owned by the demo user: needs the user's bearer token.
    owned = store.create_check("consort-2010", "telephone-coaching-rct.pdf", demo_user.id, check_id="demo-private", created_at=t - timedelta(hours=1))
    owned.document = doc
    owned.check.results = build_demo_results("consort-2010", doc)
    owned.check.results[2].user_override = "reported"
    owned.check.results[2].user_location = "Methods, p.3, ‘Trial design’"
    owned.check.status = "done"
    owned.check.summary = summarise(owned.check.results)

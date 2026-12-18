import pytest
from fastapi.testclient import TestClient

from consort_check_backend.main import Settings, create_app
from consort_check_backend.store import DEMO_EMAIL, DEMO_PASSWORD

MANUSCRIPT = """Exercise therapy versus usual care for chronic knee pain: a randomised controlled trial

Abstract

Background: Knee pain is common. We tested whether supervised exercise reduces pain at 6 months.

Methods: In this parallel-group randomised trial, 200 adults were allocated 1:1 to exercise or usual care. The primary outcome was pain at 6 months.

Introduction

Chronic knee pain affects many older adults. We hypothesised that supervised exercise would reduce pain compared with usual care.

Methods

Trial design
This was a parallel-group trial with 1:1 allocation conducted in 10 clinics.

Outcomes
The primary outcome was pain on a 0-10 scale at 6 months. Secondary outcomes were function and quality of life.

Randomisation
A computer-generated sequence with permuted blocks was prepared by an independent statistician. Allocation was concealed using a central web-based system.

Blinding
This was an open-label trial; participants and physiotherapists were not blinded.

Results

Of 350 people screened, 200 were randomised. Adverse events were rare and similar between groups.

Discussion

Supervised exercise modestly reduced pain.

Funding

This trial was funded by a national research grant. The funder had no role in the trial.
"""


@pytest.fixture
def app():
    # A fresh in-memory SQLite database per test.
    return create_app(Settings(cors_origins=["http://localhost:5173"], stage_delay=0, seed=True, database_url="sqlite://"))


@pytest.fixture
def client(app):
    with TestClient(app) as c:  # runs the lifespan: creates the schema and seeds
        yield c


@pytest.fixture
def store(app, client):
    return app.state.store


@pytest.fixture
def demo_token(client):
    r = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
    assert r.status_code == 200
    return r.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}

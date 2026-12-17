"""Shared pytest fixtures for the PawPulse test-suite.

Every test gets its own copy of a single seeded SQLite world so tests are
order-independent. The copy is a plain file copy of a checkpointed template.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Importing ``src.backend.main`` instantiates the module-level app; point that
# throwaway instance at a temp DB and skip seeding so importing tests never
# touches the developer's data/pawpulse.db.
_IMPORT_DB = Path(tempfile.gettempdir()) / "pawpulse_pytest_import.db"
for _suffix in ("", "-wal", "-shm"):
    try:
        Path(str(_IMPORT_DB) + _suffix).unlink()
    except FileNotFoundError:
        pass
os.environ["PAWPULSE_DB_PATH"] = str(_IMPORT_DB)
os.environ["PAWPULSE_SKIP_SEED"] = "1"
os.environ["PAWPULSE_MIN_DWELL_MS"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from src.backend import db, security  # noqa: E402
from src.backend.main import create_app  # noqa: E402

# Restore normal defaults for the test runs themselves.
del os.environ["PAWPULSE_SKIP_SEED"]
del os.environ["PAWPULSE_DB_PATH"]


@pytest.fixture(scope="session")
def seeded_template(tmp_path_factory):
    """One freshly seeded database shared (read-only) by all test copies."""
    path = tmp_path_factory.mktemp("pawpulse_template") / "template.db"
    db.init_db(path, seed=True)
    conn = db.connect(path)
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()
    return path


@pytest.fixture()
def app(seeded_template, tmp_path):
    db_file = tmp_path / "pawpulse_test.db"
    shutil.copyfile(seeded_template, db_file)
    security.rate_limiter.reset()
    application = create_app(db_path=db_file, seed=False)
    yield application
    security.rate_limiter.reset()


@pytest.fixture()
def client(app):
    with TestClient(app) as c:
        yield c


def nonce_token(client: TestClient, form: str = "donate") -> str:
    r = client.get("/api/security/nonce", params={"form": form})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["form"] == form
    assert body["token"].count(".") == 2
    return body["token"]


def first_open_mission(client: TestClient) -> dict:
    r = client.get("/api/feed", params={"status": "open", "limit": 60})
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert items, "seeded world should contain open missions"
    return next(m for m in items if float(m["raised_myr"]) < float(m["goal_myr"]))


# Valid Studio payloads mirroring the three UI presets ------------------------
LEGIT_PAYLOAD = {
    "species": 2,
    "pet_name": "Mochi",
    "breed": "Domestic Short Hair",
    "age_months": 14,
    "gender": 2,
    "state": "Selangor",
    "health": 1,
    "fee": 0,
    "vaccinated": 1,
    "dewormed": 1,
    "sterilized": 1,
    "photo_amt": 6,
    "video_amt": 0,
    "description": (
        "Meet Mochi, a sweet tabby rescued near Shah Alam. She is vaccinated, "
        "dewormed and litter trained, loves cuddles and gets along with children. "
        "DM us to arrange a meet-and-greet in Selangor."
    ),
    "requested_goal": 450,
    "duration_days": 30,
    "sponsor_match": 1,
    "applicant_name": "Nurul Huda",
    "rescuer_name": "Nurul Huda",
    "org_type": "individual",
    "contact_email": "nurul@example.my",
    "contact_phone": "+60123456789",
    "rescuer_verified": True,
    "account_age_days": 420,
    "campaigns_last_30d": 1,
    "bank_change_days": 999,
    "photo_reuse_sim": 0.05,
    "donor_velocity_1h": 2,
    "unique_ip_ratio": 0.92,
    "identity_mismatch": 0.05,
    "prior_flags": 0,
    "phone_verified": True,
    "id_verified": True,
}

NEWBIE_PAYLOAD = {
    "species": 1,
    "pet_name": "Biscuit",
    "breed": "Mixed Breed",
    "age_months": 8,
    "gender": 1,
    "state": "Johor",
    "health": 2,
    "fee": 0,
    "vaccinated": 2,
    "dewormed": 2,
    "sterilized": 2,
    "photo_amt": 4,
    "video_amt": 0,
    "description": (
        "Biscuit was found wandering near a construction site in Johor Bahru. "
        "He is friendly with people and other dogs, and we are raising funds for "
        "his vaccination and food while he waits for a foster family. We are a new "
        "small rescue group and this is our first listing."
    ),
    "requested_goal": 900,
    "duration_days": 30,
    "sponsor_match": 0,
    "applicant_name": "Farhana Yusof",
    "rescuer_name": "Farhana Yusof",
    "org_type": "individual",
    "contact_email": "farhana@example.my",
    "contact_phone": "+60135550123",
    "rescuer_verified": False,
    "account_age_days": 25,
    "campaigns_last_30d": 1,
    "bank_change_days": 999,
    "photo_reuse_sim": 0.1,
    "donor_velocity_1h": 1,
    "unique_ip_ratio": 0.8,
    "identity_mismatch": 0.12,
    "prior_flags": 0,
    "phone_verified": False,
    "id_verified": False,
}

REDFLAG_PAYLOAD = {
    "species": 2,
    "pet_name": "URGENT",
    "breed": "Mixed Breed",
    "age_months": 8,
    "gender": 2,
    "state": "Selangor",
    "health": 2,
    "fee": 0,
    "vaccinated": 3,
    "dewormed": 3,
    "sterilized": 3,
    "photo_amt": 0,
    "video_amt": 0,
    "description": "URGENT URGENT help my cat surgery NOW!!! send money fast!!!",
    "requested_goal": 4800,
    "duration_days": 14,
    "sponsor_match": 0,
    "applicant_name": "Quick Fund",
    "rescuer_name": "Quick Fund",
    "org_type": "individual",
    "contact_email": "quick@example.my",
    "contact_phone": "+60123456789",
    "rescuer_verified": False,
    "account_age_days": 1,
    "campaigns_last_30d": 6,
    "bank_change_days": 2,
    "photo_reuse_sim": 0.9,
    "donor_velocity_1h": 40,
    "unique_ip_ratio": 0.12,
    "identity_mismatch": 0.85,
    "prior_flags": 2,
    "phone_verified": False,
    "id_verified": False,
}

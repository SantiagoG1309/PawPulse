"""Runtime configuration for the PawPulse API (all values overridable by env vars)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
ARTIFACTS_DIR = ROOT / "artifacts"
STATIC_DIR = ROOT / "app" / "static"
DEFAULT_DB = DATA_DIR / "pawpulse.db"

PRODUCT_NAME = "PawPulse"
CURRENCY = "MYR"


def db_path() -> Path:
    return Path(os.environ.get("PAWPULSE_DB_PATH", str(DEFAULT_DB)))


def min_dwell_ms() -> int:
    """Minimum time between issuing a form nonce and submitting it (anti-bot)."""
    try:
        return int(os.environ.get("PAWPULSE_MIN_DWELL_MS", "900"))
    except ValueError:
        return 900


def seed_enabled() -> bool:
    return os.environ.get("PAWPULSE_SKIP_SEED", "0") != "1"


# ---- money rules -----------------------------------------------------------
DONATION_MIN_MYR = 5.0
DONATION_MAX_MYR = 2000.0
GOAL_MIN_MYR = 100.0
GOAL_MAX_MYR = 10000.0
PLATFORM_FEE_RATE = 0.05  # success fee retained from released funds
DONOR_TIP_RATE = 0.02  # optional donor top-up (opt-in)
FURKEEP_PRICE_MYR = 5.0
FURKEEP_RESCUE_SHARE = 0.60  # RM 3 of RM 5 funds the rescue pool
FURKEEP_PLATFORM_SHARE = 0.40  # RM 2 of RM 5 platform ops
SPONSOR_COMMIT_MYR = 500.0  # monthly sponsor pool per 1,000 active users
SPONSOR_PASS_THROUGH = 0.85

ALLOWED_STATES = [
    "Selangor",
    "Kuala Lumpur",
    "Pulau Pinang",
    "Johor",
    "Perak",
    "Melaka",
    "Negeri Sembilan",
    "Pahang",
    "Sabah",
    "Sarawak",
    "Kedah",
    "Kelantan",
    "Terengganu",
    "Putrajaya",
    "Labuan",
    "Perlis",
    "Other",
]
ALLOWED_METHODS = ["fpx", "card", "ewallet"]
SEED_MISSIONS = 140
SEED_FRAUD_APPLICATIONS = 20

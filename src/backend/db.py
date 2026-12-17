"""SQLite schema, connection helper and deterministic synthetic world seeding."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import config
from .ledger import credit_mission, ledger_add, utcnow_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS missions (
    id TEXT PRIMARY KEY,
    pet_id TEXT, rescuer_id TEXT, rescuer_name TEXT, org_type TEXT,
    rescuer_verified INTEGER DEFAULT 0, rescuer_trust REAL DEFAULT 0.5,
    state TEXT, pet_name TEXT, species INTEGER, breed TEXT, age_months REAL, gender INTEGER DEFAULT 2,
    health INTEGER DEFAULT 1, vaccinated INTEGER DEFAULT 2, dewormed INTEGER DEFAULT 2,
    sterilized INTEGER DEFAULT 2, description TEXT, photo_amt INTEGER DEFAULT 0,
    video_amt INTEGER DEFAULT 0, fee INTEGER DEFAULT 0,
    goal_myr REAL, suggested_goal_myr REAL, duration_days INTEGER DEFAULT 30,
    sponsor_match REAL DEFAULT 0, raised_myr REAL DEFAULT 0,
    status TEXT DEFAULT 'open', source TEXT DEFAULT 'seeded',
    created_at TEXT, deadline_at TEXT, funded_at TEXT, released_myr REAL DEFAULT 0,
    p_stall REAL, urgency_score REAL, urgency_reasons TEXT,
    p_full_at_goal REAL, expected_released_myr REAL, description_quality REAL,
    ai_meta TEXT, risk_score REAL, risk_tier TEXT, risk_reasons TEXT,
    applicant_name TEXT, contact_email TEXT, client_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_missions_status ON missions(status);
CREATE INDEX IF NOT EXISTS idx_missions_urgency ON missions(urgency_score);
CREATE TABLE IF NOT EXISTS applications (
    id TEXT PRIMARY KEY,
    mission_id TEXT,
    created_at TEXT,
    applicant_name TEXT,
    org_type TEXT,
    state TEXT,
    features TEXT,
    risk_score REAL,
    risk_probability REAL,
    supervised_probability REAL,
    anomaly_percentile REAL,
    tier TEXT,
    decision TEXT,
    reasons TEXT,
    rule_hits TEXT,
    status TEXT DEFAULT 'pending',
    reviewed_at TEXT,
    reviewer_note TEXT,
    source TEXT DEFAULT 'studio'
);
CREATE INDEX IF NOT EXISTS idx_applications_status ON applications(status);
CREATE TABLE IF NOT EXISTS donations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ref TEXT UNIQUE,
    mission_id TEXT,
    donor_id TEXT,
    donor_name TEXT,
    amount_myr REAL,
    tip_myr REAL DEFAULT 0,
    method TEXT,
    channel TEXT DEFAULT 'donation',
    status TEXT DEFAULT 'cleared',
    risk_flags TEXT,
    risk_reason TEXT,
    client_id TEXT,
    idempotency_key TEXT UNIQUE,
    created_at TEXT,
    reviewed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_donations_mission ON donations(mission_id);
CREATE INDEX IF NOT EXISTS idx_donations_status ON donations(status);
CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT,
    bucket TEXT,
    direction TEXT,
    amount_myr REAL,
    mission_id TEXT,
    ref TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS idx_ledger_ts ON ledger(ts);
CREATE TABLE IF NOT EXISTS challenges (
    id TEXT PRIMARY KEY,
    title TEXT,
    description TEXT,
    points INTEGER,
    verification TEXT,
    icon TEXT,
    requires_ref INTEGER DEFAULT 0,
    min_chars INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS challenge_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    challenge_id TEXT,
    actor_name TEXT,
    client_id TEXT,
    action_ref TEXT,
    content_fingerprint TEXT,
    points_awarded INTEGER DEFAULT 0,
    verified INTEGER DEFAULT 0,
    bot_flags TEXT,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_actions_challenge ON challenge_actions(challenge_id);
CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ref TEXT UNIQUE,
    subscriber_name TEXT,
    email TEXT,
    pet_name TEXT,
    plan TEXT,
    price_myr REAL,
    rescue_share_myr REAL,
    platform_share_myr REAL,
    status TEXT,
    client_id TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS sponsors (
    id TEXT PRIMARY KEY,
    name TEXT,
    monthly_myr REAL,
    pass_through_pct REAL,
    status TEXT,
    since TEXT
);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
    except sqlite3.DatabaseError:
        pass
    return conn


def init_db(path: str | Path, seed: bool = True) -> None:
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
        if seed and config.seed_enabled():
            row = conn.execute("SELECT value FROM meta WHERE key = 'seeded'").fetchone()
            if row is None:
                seed_world(conn)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Seeding
# ---------------------------------------------------------------------------
def _seed_missions(conn) -> list[dict]:
    from ..ml import features as F
    from ..ml.registry import ModelRegistry

    reg = ModelRegistry.instance()
    rng = np.random.default_rng(2027)
    now = datetime.now(timezone.utc)

    campaigns = pd.read_csv(config.DATA_DIR / "campaigns.csv")
    pets = pd.read_csv(config.DATA_DIR / "pets.csv")
    rescuers = pd.read_csv(config.DATA_DIR / "rescuers.csv").set_index("rescuer_id")

    n = config.SEED_MISSIONS
    funded_idx = campaigns.index[campaigns["fully_funded"] == 1].to_numpy()
    open_idx = campaigns.index[campaigns["fully_funded"] == 0].to_numpy()
    n_funded = n // 2
    pick = np.concatenate(
        [
            rng.choice(funded_idx, size=min(n_funded, len(funded_idx)), replace=False),
            rng.choice(open_idx, size=min(n - n_funded, len(open_idx)), replace=False),
        ]
    )
    rng.shuffle(pick)
    sel = campaigns.loc[pick].reset_index(drop=True)
    pet_sel = pets.set_index("pet_id").loc[sel["pet_id"]].reset_index()

    sc = reg.score_pets(pet_sel)
    Xp = sc["features"].reset_index(drop=True)
    p_stall = np.asarray(sc["p_stall"], dtype=float)
    dq = Xp["desc_quality_score"].to_numpy(dtype=float)
    norm_pets = sc["pets"].reset_index(drop=True)
    trusts = rescuers.loc[sel["rescuer_id"], "trust_score"].to_numpy(dtype=float)
    verified = rescuers.loc[sel["rescuer_id"], "verified"].to_numpy(dtype=int)

    Xc = F.build_funding_features(
        Xp,
        trusts,
        sel["goal_myr"].to_numpy(float),
        sel["duration_days"].to_numpy(float),
        sel["sponsor_match"].to_numpy(float),
        np.maximum(sel["photos"].to_numpy(float), 1.0),
        100.0 * p_stall,
        include_svd=True,
    )
    p_full = reg.funding.predict_proba(Xc)[:, 1]

    created_missions = []
    for i, row in sel.iterrows():
        pet = norm_pets.iloc[i].to_dict()
        meta = reg.medical_priority(
            {**pet, "p_stall": float(p_stall[i]), "desc_quality_score": float(dq[i])}
        )
        priority_score, reasons = meta
        trust = float(trusts[i])
        goal = float(row["goal_myr"])
        duration = int(row["duration_days"])
        is_funded = int(row["fully_funded"]) == 1
        if is_funded:
            funded_ago = int(rng.integers(0, 24))
            funded_at = now - timedelta(days=funded_ago, hours=int(rng.integers(0, 20)))
            created = funded_at - timedelta(
                days=int(rng.integers(2, max(3, duration - 1)))
            )
            deadline = created + timedelta(days=duration)
            if deadline < funded_at:
                deadline = funded_at
        else:
            age = int(rng.integers(1, max(2, int(duration * 0.55))))
            created = now - timedelta(days=age, hours=int(rng.integers(0, 23)))
            deadline = created + timedelta(days=duration)
            if deadline <= now + timedelta(days=1):
                deadline = now + timedelta(days=int(rng.integers(2, 8)))
        status = "funded" if is_funded else "open"
        raised0 = 0.0 if is_funded else float(min(row["raised_myr"], goal - 1.0))
        mission_id = f"PP{int(row['campaign_id'][2:]):05d}"
        rescuer_row = rescuers.loc[row["rescuer_id"]]
        rescuer_name = str(rescuer_row["rescuer_name"])
        m = {
            "id": mission_id,
            "pet_id": str(row["pet_id"]),
            "rescuer_id": str(row["rescuer_id"]),
            "rescuer_name": rescuer_name,
            "org_type": str(rescuer_row["org_type"]),
            "rescuer_verified": int(verified[i]),
            "rescuer_trust": round(trust, 4),
            "state": str(pet["State"]),
            "pet_name": str(row.get("pet_name", pet.get("pet_name", "Pet"))),
            "species": int(pet["Type"]),
            "breed": str(pet["Breed1"]),
            "age_months": float(pet["Age"]),
            "gender": int(pet["Gender"]),
            "health": int(pet["Health"]),
            "vaccinated": int(pet["Vaccinated"]),
            "dewormed": int(pet["Dewormed"]),
            "sterilized": int(pet["Sterilized"]),
            "description": str(pet["Description"]),
            "photo_amt": int(row["photos"]),
            "video_amt": int(pet["VideoAmt"]),
            "fee": int(pet["Fee"]),
            "goal_myr": goal,
            "suggested_goal_myr": None,
            "duration_days": duration,
            "sponsor_match": float(row["sponsor_match"]),
            "raised_myr": raised0,
            "status": "open" if is_funded else status,
            "source": "seeded",
            "created_at": created.isoformat(timespec="seconds"),
            "deadline_at": deadline.isoformat(timespec="seconds"),
            "funded_at": None,
            "released_myr": 0.0,
            "p_stall": round(float(p_stall[i]), 4),
            "urgency_score": round(float(priority_score), 1),
            "urgency_reasons": json.dumps(reasons),
            "p_full_at_goal": round(float(p_full[i]), 4),
            "expected_released_myr": round(float(p_full[i]) * goal, 2),
            "description_quality": round(float(dq[i]), 1),
            "ai_meta": None,
            "risk_score": None,
            "risk_tier": None,
            "risk_reasons": None,
            "applicant_name": None,
            "contact_email": None,
            "client_id": None,
        }
        cols = list(m.keys())
        conn.execute(
            f"INSERT OR IGNORE INTO missions ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            [m[c] for c in cols],
        )
        if is_funded:
            ledger_add(
                conn,
                "escrow",
                "in",
                goal,
                mission_id=mission_id,
                ref=f"seed_{mission_id}",
                note="Seeded synthetic escrow deposit",
                ts=created.isoformat(timespec="seconds"),
            )
            credit_mission(
                conn,
                mission_id,
                goal,
                ref=f"seed_release_{mission_id}",
                note="Seeded synthetic escrow release",
            )
        else:
            if raised0 > 0:
                ledger_add(
                    conn,
                    "escrow",
                    "in",
                    raised0,
                    mission_id=mission_id,
                    ref=f"seed_{mission_id}",
                    note="Seeded synthetic escrow balance",
                    ts=created.isoformat(timespec="seconds"),
                )
            created_missions.append(
                {"id": mission_id, "urgency": float(priority_score)}
            )
    return created_missions


def _seed_challenges(conn) -> None:
    challenges = [
        (
            "CH-SHARE",
            "Share 5 mission cards",
            "Share five different open rescue missions with your network today. Each share is verified with a one-time server token and deduplicated per mission.",
            50,
            "Server nonce + unique mission per day + honeypot + rate limit",
            "share",
            1,
            0,
        ),
        (
            "CH-STORY",
            "Write a story boost",
            "Write an original 140+ character story for a rescued pet. Spam links, phone numbers and duplicate copy are rejected by the bot filter.",
            80,
            "Originality fingerprint + length + spam-pattern scan + nonce",
            "story",
            1,
            140,
        ),
        (
            "CH-MATCH",
            "Bring a friend who donates",
            "Invite someone who makes their first verified donation within 48 hours. Only cleared donations count (not refunded or flagged ones).",
            120,
            "Verified cleared donation from a new donor + nonce + rate limit",
            "invite",
            0,
            0,
        ),
    ]
    for c in challenges:
        conn.execute(
            "INSERT OR IGNORE INTO challenges(id, title, description, points, verification, icon, requires_ref, min_chars) VALUES (?,?,?,?,?,?,?,?)",
            c,
        )
    now = utcnow_iso()
    seed_actions = [
        ("CH-SHARE", "Aisyah R.", "act_seed_a", "PP00001", "", 50, 1, []),
        ("CH-SHARE", "Aisyah R.", "act_seed_a", "PP00002", "", 50, 1, []),
        ("CH-STORY", "Aisyah R.", "act_seed_a", "PP00003", "hash_seed_1", 80, 1, []),
        ("CH-MATCH", "Wei Jie L.", "act_seed_w", "PP00004", "", 120, 1, []),
        ("CH-SHARE", "Wei Jie L.", "act_seed_w", "PP00005", "", 50, 1, []),
        ("CH-STORY", "Priya N.", "act_seed_p", "PP00006", "hash_seed_2", 80, 1, []),
        ("CH-SHARE", "Priya N.", "act_seed_p", "PP00007", "", 50, 1, []),
        ("CH-SHARE", "Farid M.", "act_seed_f", "PP00008", "", 50, 1, []),
        ("CH-SHARE", "Mei Ling T.", "act_seed_m", "PP00009", "", 50, 1, []),
        ("CH-STORY", "Mei Ling T.", "act_seed_m", "PP00010", "hash_seed_3", 80, 1, []),
    ]
    for cid, actor, client, ref, fp, pts, verified, flags in seed_actions:
        conn.execute(
            "INSERT INTO challenge_actions(challenge_id, actor_name, client_id, action_ref, content_fingerprint, points_awarded, verified, bot_flags, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (cid, actor, client, ref, fp, pts, verified, json.dumps(flags), now),
        )


def _seed_fraud_queue(conn) -> None:
    from ..ml.registry import ModelRegistry

    reg = ModelRegistry.instance()
    rng = np.random.default_rng(77)
    df = pd.read_csv(config.DATA_DIR / "fraud_applications.csv")
    hi = df.sort_values("p_fraud_true", ascending=False).head(8).index.to_numpy()
    rest = df.drop(index=hi).index.to_numpy()
    pick = np.concatenate(
        [
            hi,
            rng.choice(
                rest,
                size=max(config.SEED_FRAUD_APPLICATIONS - len(hi), 0),
                replace=False,
            ),
        ]
    )
    sel = df.loc[pick].reset_index(drop=True)
    now = utcnow_iso()
    payloads = []
    for i, row in sel.iterrows():
        payloads.append(
            {
                "species": row["species"],
                "account_age_days": float(row["account_age_days"]),
                "campaigns_last_30d": float(row["campaigns_last_30d"]),
                "phone_verified": float(row["phone_verified"]),
                "id_verified": float(row["id_verified"]),
                "bank_change_days": float(row["bank_change_days"]),
                "goal_myr": float(row["goal_myr"]),
                "photo_count": float(row["photo_count"]),
                "photo_reuse_sim": float(row["photo_reuse_sim"]),
                "desc_reuse_sim": float(row["desc_reuse_sim"]),
                "donor_velocity_1h": float(row["donor_velocity_1h"]),
                "unique_ip_ratio": float(row["unique_ip_ratio"]),
                "identity_mismatch": float(row["identity_mismatch"]),
                "urgency_words": float(row["urgency_words"]),
                "contact_plausible": float(row["contact_plausible"]),
                "prior_flags": float(row["prior_flags"]),
            }
        )
    results = reg.score_fraud_batch(payloads)
    for i, row in sel.iterrows():
        res = results[i]
        conn.execute(
            "INSERT OR IGNORE INTO applications(id, mission_id, created_at, applicant_name, org_type, state, features, risk_score, risk_probability, supervised_probability, anomaly_percentile, tier, decision, reasons, rule_hits, status, source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                f"FA{int(row['application_id'][2:]):05d}",
                None,
                now,
                f"Seeded applicant {row['application_id']}",
                "individual",
                "Selangor",
                json.dumps(payloads[i]),
                res["risk_score"],
                res["risk_probability"],
                res["supervised_probability"],
                res["anomaly_percentile"],
                res["tier"],
                res["decision"],
                json.dumps(res["reasons"]),
                json.dumps(res["rule_hits"]),
                "pending",
                "seeded",
            ),
        )


def seed_world(conn) -> None:
    """Populate a fresh database with the synthetic demo world (idempotent)."""
    now = datetime.now(timezone.utc)
    rng = np.random.default_rng(99)

    open_missions = _seed_missions(conn)
    _seed_challenges(conn)
    _seed_fraud_queue(conn)

    # sponsors (monthly commitments; RM 500 total = RM 500 per 1,000 active users)
    sponsors = [
        ("SP-KOPI", "KopiKita Roasters", 250.0, 0.85),
        ("SP-MEOW", "MeowBank Digital", 150.0, 0.85),
        ("SP-VET", "Selangor Vet Group", 100.0, 0.85),
    ]
    for sid, name, amt, pct in sponsors:
        conn.execute(
            "INSERT OR IGNORE INTO sponsors(id, name, monthly_myr, pass_through_pct, status, since) VALUES (?,?,?,?,?,?)",
            (sid, name, amt, pct, "active", "2026-12-01"),
        )
    ledger_add(
        conn,
        "sponsor_pool",
        "in",
        500.0,
        ref="seed_sponsors",
        note="Monthly sponsor commitments (KopiKita, MeowBank, Selangor Vet Group)",
    )

    # FurKeep premium subscribers -> rescue pool -> AI-routed grants to urgent open missions
    subs = [
        ("Nadia & Mochi", "nadia@example.my", "Mochi"),
        ("Daniel & Luna", "daniel@example.my", "Luna"),
        ("Sofia & Milo", "sofia@example.my", "Milo"),
        ("Hafiz & Coco", "hafiz@example.my", "Coco"),
        ("Amira & Bella", "amira@example.my", "Bella"),
    ]
    open_sorted = sorted(open_missions, key=lambda m: -m["urgency"])
    for idx, (name, email, pet) in enumerate(subs):
        ref = f"sim_furk_{idx + 1:04d}"
        created = (now - timedelta(days=int(rng.integers(1, 20)))).isoformat(
            timespec="seconds"
        )
        conn.execute(
            "INSERT OR IGNORE INTO subscriptions(ref, subscriber_name, email, pet_name, plan, price_myr, rescue_share_myr, platform_share_myr, status, client_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                ref,
                name,
                email,
                pet,
                "furkeep",
                5.0,
                3.0,
                2.0,
                "active",
                "seed",
                created,
            ),
        )
        ledger_add(
            conn,
            "rescue_pool",
            "in",
            3.0,
            ref=ref,
            note=f"FurKeep rescue share ({name})",
        )
        ledger_add(
            conn,
            "platform",
            "in",
            2.0,
            ref=ref,
            note=f"FurKeep platform share ({name})",
        )
        target = None
        for m in open_sorted:
            r = conn.execute(
                "SELECT status FROM missions WHERE id = ?", (m["id"],)
            ).fetchone()
            if r and r["status"] == "open":
                target = m["id"]
                break
        if target:
            grant_ref = f"{ref}_grant"
            ledger_add(
                conn,
                "rescue_pool",
                "out",
                3.0,
                mission_id=target,
                ref=grant_ref,
                note="Rescue-pool grant routed by urgency model",
            )
            ledger_add(
                conn,
                "escrow",
                "in",
                3.0,
                mission_id=target,
                ref=grant_ref,
                note="FurKeep rescue pool grant into mission escrow",
            )
            conn.execute(
                "INSERT INTO donations(ref, mission_id, donor_id, donor_name, amount_myr, tip_myr, method, channel, status, risk_flags, client_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    grant_ref,
                    target,
                    "FURKEEP",
                    "FurKeep Rescue Pool",
                    3.0,
                    0.0,
                    "premium_split",
                    "furkeep_pool",
                    "cleared",
                    "[]",
                    "seed",
                    created,
                ),
            )
            credit_mission(
                conn, target, 3.0, ref=grant_ref, note="FurKeep rescue pool grant"
            )

    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES ('seeded', ?)", (utcnow_iso(),)
    )
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('seed_version', '1')")
    conn.commit()

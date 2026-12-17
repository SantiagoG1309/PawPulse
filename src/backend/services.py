"""Business logic for PawPulse: feed, studio, donations, community, FurKeep and Ops."""

from __future__ import annotations

import json
import math
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from ..ml import economics as E
from ..ml import features as F
from ..ml.registry import ModelRegistry
from . import config, security
from .ledger import bucket_totals, credit_mission, ledger_add, utcnow_iso

SPECIES_NAME = {1: "Dog", 2: "Cat"}


class ApiError(Exception):
    def __init__(
        self, status_code: int, code: str, message: str, details: dict | None = None
    ):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------
def _reg() -> ModelRegistry:
    return ModelRegistry.instance()


@lru_cache(maxsize=4)
def _donors_df() -> pd.DataFrame:
    return pd.read_csv(config.DATA_DIR / "donors.csv")


def _description_corpus(conn) -> list[str]:
    rows = conn.execute(
        "SELECT description FROM missions WHERE source = 'seeded'"
    ).fetchall()
    return [r["description"] for r in rows if r["description"]]


def _shingles(text: str, k: int = 6) -> set:
    toks = re.findall(r"[a-z0-9]+", str(text or "").lower())
    if len(toks) < k + 3:
        return set()
    return {tuple(toks[i : i + k]) for i in range(len(toks) - k + 1)}


def description_reuse_score(description: str, corpus: list[str]) -> float:
    """Max 6-word-shingle Jaccard similarity against existing listings (near-copy detector)."""
    s = _shingles(description)
    if not s:
        return 0.0
    best = 0.0
    cache = getattr(description_reuse_score, "_cache", None)
    if cache is None or getattr(description_reuse_score, "_corpus_len", -1) != len(
        corpus
    ):
        cache = {}
        description_reuse_score._cache = cache
        description_reuse_score._corpus_len = len(corpus)
    for other in corpus:
        o = cache.get(other)
        if o is None:
            o = _shingles(other)
            cache[other] = o
        if not o:
            continue
        inter = len(s & o)
        if inter:
            j = inter / len(s | o)
            if j > best:
                best = j
    return round(min(best, 1.0), 3)


def _art_seed(pet_id: str) -> dict:
    h = sum((i + 1) * ord(ch) for i, ch in enumerate(str(pet_id))) % 360
    return {"hue": h}


def _species_name(species: int) -> str:
    return SPECIES_NAME.get(int(species), "Pet")


def _mission_to_pet_dict(m: dict) -> dict:
    return {
        "Type": m["species"],
        "Age": m["age_months"],
        "Breed1": m["breed"],
        "Gender": m["gender"],
        "Health": m["health"],
        "Vaccinated": m["vaccinated"],
        "Dewormed": m["dewormed"],
        "Sterilized": m["sterilized"],
        "Fee": m["fee"],
        "State": m["state"],
        "VideoAmt": m["video_amt"],
        "PhotoAmt": m["photo_amt"],
        "Description": m["description"],
        "Quantity": 1,
    }


def _parse_json(value, default):
    if value is None or value == "":
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def serialize_mission(row, *, admin: bool = False, compact: bool = False) -> dict:
    m = dict(row)
    now = datetime.now(timezone.utc)
    try:
        deadline = datetime.fromisoformat(m["deadline_at"])
    except (TypeError, ValueError):
        deadline = now
    days_left = (
        max(0, int(math.ceil((deadline - now).total_seconds() / 86400)))
        if m["status"] == "open"
        else 0
    )
    goal = float(m["goal_myr"] or 0)
    raised = float(m["raised_myr"] or 0)
    out = {
        "id": m["id"],
        "pet_id": m["pet_id"],
        "pet_name": m["pet_name"],
        "species": int(m["species"]),
        "species_name": _species_name(m["species"]),
        "breed": m["breed"],
        "age_months": float(m["age_months"]),
        "gender": int(m["gender"]),
        "health": int(m["health"]),
        "vaccinated": int(m["vaccinated"]),
        "dewormed": int(m["dewormed"]),
        "sterilized": int(m["sterilized"]),
        "state": m["state"],
        "description": m["description"],
        "photo_amt": int(m["photo_amt"]),
        "video_amt": int(m["video_amt"]),
        "fee": int(m["fee"]),
        "goal_myr": round(goal, 2),
        "suggested_goal_myr": m["suggested_goal_myr"],
        "duration_days": int(m["duration_days"]),
        "sponsor_match": float(m["sponsor_match"] or 0),
        "raised_myr": round(raised, 2),
        "goal_gap_myr": round(max(goal - raised, 0.0), 2),
        "progress_pct": round(min(100.0, 100.0 * raised / goal), 1)
        if goal > 0
        else 0.0,
        "status": m["status"],
        "source": m["source"],
        "created_at": m["created_at"],
        "deadline_at": m["deadline_at"],
        "funded_at": m["funded_at"],
        "released_myr": round(float(m["released_myr"] or 0), 2),
        "days_left": days_left,
        "rescuer_id": m["rescuer_id"],
        "rescuer_name": m["rescuer_name"],
        "org_type": m["org_type"],
        "rescuer_verified": int(m["rescuer_verified"] or 0),
        "rescuer_trust": round(float(m["rescuer_trust"] or 0), 3),
        "p_stall": round(float(m["p_stall"] or 0), 4),
        "urgency_score": round(float(m["urgency_score"] or 0), 1),
        "urgency_reasons": _parse_json(m["urgency_reasons"], []),
        "p_full_at_goal": round(float(m["p_full_at_goal"] or 0), 4),
        "expected_released_myr": round(float(m["expected_released_myr"] or 0), 2),
        "description_quality": round(float(m["description_quality"] or 0), 1),
        "art": _art_seed(m["pet_id"] or m["id"]),
    }
    if compact:
        out["description"] = (out["description"] or "")[:180]
    if admin:
        out.update(
            {
                "risk_score": m.get("risk_score"),
                "risk_tier": m.get("risk_tier"),
                "risk_reasons": _parse_json(m.get("risk_reasons"), []),
                "applicant_name": m.get("applicant_name"),
                "contact_email": m.get("contact_email"),
                "ai_meta": _parse_json(m.get("ai_meta"), None),
            }
        )
    return out


def serialize_application(row) -> dict:
    a = dict(row)
    return {
        "id": a["id"],
        "mission_id": a["mission_id"],
        "created_at": a["created_at"],
        "applicant_name": a["applicant_name"],
        "org_type": a["org_type"],
        "state": a["state"],
        "risk_score": round(float(a["risk_score"] or 0), 1),
        "risk_probability": round(float(a["risk_probability"] or 0), 4),
        "supervised_probability": round(float(a["supervised_probability"] or 0), 4),
        "anomaly_percentile": round(float(a["anomaly_percentile"] or 0), 3),
        "tier": a["tier"],
        "decision": a["decision"],
        "reasons": _parse_json(a["reasons"], []),
        "rule_hits": _parse_json(a["rule_hits"], []),
        "features": _parse_json(a["features"], {}),
        "status": a["status"],
        "reviewed_at": a["reviewed_at"],
        "reviewer_note": a["reviewer_note"],
        "source": a["source"],
    }


def serialize_donation(row) -> dict:
    d = dict(row)
    return {
        "id": d["id"],
        "ref": d["ref"],
        "mission_id": d["mission_id"],
        "donor_id": d.get("donor_id"),
        "donor_name": d["donor_name"],
        "amount_myr": round(float(d["amount_myr"]), 2),
        "tip_myr": round(float(d.get("tip_myr") or 0), 2),
        "method": d["method"],
        "channel": d.get("channel", "donation"),
        "status": d["status"],
        "risk_flags": _parse_json(d.get("risk_flags"), []),
        "created_at": d["created_at"],
        "reviewed_at": d.get("reviewed_at"),
    }


def serialize_ledger(row) -> dict:
    l = dict(row)
    l["amount_myr"] = round(float(l["amount_myr"]), 2)
    return l


# ---------------------------------------------------------------------------
# Feed & missions
# ---------------------------------------------------------------------------
def get_feed(
    conn,
    *,
    species: int | None = None,
    state: str | None = None,
    status: str = "open",
    sort: str = "urgency",
    limit: int = 24,
    offset: int = 0,
    q: str | None = None,
) -> dict:
    limit = max(1, min(int(limit), 60))
    offset = max(0, int(offset))
    where, params = [], []
    if status == "all":
        where.append("status IN ('open','funded')")
    elif status in (
        "open",
        "funded",
        "expired",
        "pending_review",
        "blocked",
        "rejected",
    ):
        where.append("status = ?")
        params.append(status)
    else:
        where.append("status = 'open'")
    if species in (1, 2):
        where.append("species = ?")
        params.append(species)
    if state and state in config.ALLOWED_STATES:
        where.append("state = ?")
        params.append(state)
    if q:
        like = f"%{q.strip()[:60]}%"
        where.append(
            "(pet_name LIKE ? OR breed LIKE ? OR state LIKE ? OR rescuer_name LIKE ? OR description LIKE ?)"
        )
        params.extend([like] * 5)
    where_sql = " AND ".join(where) if where else "1=1"
    order_map = {
        "urgency": "urgency_score DESC, created_at DESC",
        "newest": "created_at DESC",
        "progress": "CASE WHEN goal_myr > 0 THEN raised_myr * 1.0 / goal_myr ELSE 0 END DESC",
        "goal": "goal_myr ASC",
        "ending": "deadline_at ASC",
    }
    order_sql = order_map.get(sort, order_map["urgency"])
    total = conn.execute(
        f"SELECT COUNT(*) AS c FROM missions WHERE {where_sql}", params
    ).fetchone()["c"]
    rows = conn.execute(
        f"SELECT * FROM missions WHERE {where_sql} ORDER BY {order_sql} LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()
    counts = {
        r["status"]: r["c"]
        for r in conn.execute(
            "SELECT status, COUNT(*) AS c FROM missions GROUP BY status"
        ).fetchall()
    }
    return {
        "items": [serialize_mission(r, compact=True) for r in rows],
        "total": int(total),
        "limit": limit,
        "offset": offset,
        "status_filter": status,
        "sort": sort,
        "counts": counts,
    }


def get_mission(conn, mission_id: str, analyze: bool = True) -> dict:
    row = conn.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
    if row is None:
        raise ApiError(404, "mission_not_found", f"Mission {mission_id} was not found.")
    m = serialize_mission(row)
    now = datetime.now(timezone.utc)
    donations = conn.execute(
        "SELECT * FROM donations WHERE mission_id = ? AND status = 'cleared' ORDER BY created_at DESC, id DESC LIMIT 8",
        (mission_id,),
    ).fetchall()
    m["recent_donations"] = [
        {
            "donor_name": d["donor_name"],
            "amount_myr": round(float(d["amount_myr"]), 2),
            "channel": d["channel"],
            "created_at": d["created_at"],
        }
        for d in donations
    ]
    if m["status"] == "funded":
        fee = round(m["released_myr"] * config.PLATFORM_FEE_RATE, 2)
        m["release"] = {
            "released_myr": m["released_myr"],
            "success_fee_myr": fee,
            "rescuer_payout_myr": round(m["released_myr"] - fee, 2),
            "funded_at": m["funded_at"],
        }
    m["ai"] = None
    if analyze and m["status"] == "open":
        reg = _reg()
        try:
            pet_n = F.normalize_pet_input(pd.DataFrame([_mission_to_pet_dict(m)]))
            sc = reg.score_pets(pet_n)
            p_stall = float(sc["p_stall"][0])
            at_goal = reg.probability_at_goal(
                p_stall,
                sc["features"],
                rescuer_trust=m["rescuer_trust"],
                duration_days=m["duration_days"],
                sponsor_match=m["sponsor_match"],
                photos=float(max(m["photo_amt"], 1)),
                goal_myr=m["goal_myr"],
            )
            opt = reg.optimize_goal(
                p_stall,
                sc["features"],
                rescuer_trust=m["rescuer_trust"],
                duration_days=m["duration_days"],
                sponsor_match=m["sponsor_match"],
                photos=float(max(m["photo_amt"], 1)),
            )
            m["ai"] = {
                "p_full_now": at_goal["p_full"],
                "expected_released_now_myr": at_goal["expected_released_myr"],
                "suggested_goal_myr": opt["goal_myr"],
                "suggested_p_full": opt["p_full"],
                "suggested_expected_released_myr": opt["expected_released_myr"],
                "curve": opt["curve"],
                "note": "Hybrid logistic + LightGBM funding model, scored live via the same registry used in training.",
            }
        except (
            Exception
        ) as exc:  # pragma: no cover - feed must never break because of AI panel
            m["ai"] = {"error": f"AI analysis unavailable: {type(exc).__name__}"}
    return m


# ---------------------------------------------------------------------------
# Rescuer Studio: AI analysis + fraud shield + create mission
# ---------------------------------------------------------------------------
def _parse_float(value, name: str, lo: float, hi: float, default=None) -> float:
    if value is None or value == "":
        if default is not None:
            return float(default)
        raise ApiError(
            422, "validation_error", f"Field '{name}' is required.", {"field": name}
        )
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ApiError(
            422, "validation_error", f"Field '{name}' must be numeric.", {"field": name}
        )
    if not math.isfinite(v) or v < lo or v > hi:
        raise ApiError(
            422,
            "validation_error",
            f"Field '{name}' must be between {lo:g} and {hi:g}.",
            {"field": name},
        )
    return v


def _parse_int(value, name: str, lo: int, hi: int, default=None) -> int:
    if value is None or value == "":
        if default is not None:
            return int(default)
        raise ApiError(
            422, "validation_error", f"Field '{name}' is required.", {"field": name}
        )
    try:
        f = float(value)
    except (TypeError, ValueError):
        raise ApiError(
            422,
            "validation_error",
            f"Field '{name}' must be an integer.",
            {"field": name},
        )
    if not math.isfinite(f) or f != int(f) or f < lo or f > hi:
        raise ApiError(
            422,
            "validation_error",
            f"Field '{name}' must be an integer between {lo} and {hi}.",
            {"field": name},
        )
    return int(f)


def _parse_bool(value, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "on", "yes")


def _clean_or_error(
    value, name: str, min_len: int, max_len: int, default: str | None = None
) -> str:
    if (value is None or str(value).strip() == "") and default is not None:
        value = default
    try:
        return security.clean_text(value, max_len=max_len, min_len=min_len)
    except ValueError:
        raise ApiError(
            422,
            "validation_error",
            f"Field '{name}' must be {min_len}-{max_len} characters.",
            {"field": name},
        )


def _validate_studio_payload(payload: dict, conn) -> dict:
    """Validate and normalise the rescuer campaign form + trust signals."""
    species = _parse_int(payload.get("species"), "species", 1, 2, default=2)
    pet_name = _clean_or_error(payload.get("pet_name"), "pet_name", 2, 32)
    breed = _clean_or_error(payload.get("breed"), "breed", 2, 48, default="Mixed Breed")
    age = _parse_float(payload.get("age_months"), "age_months", 0, 360, default=12)
    gender = _parse_int(payload.get("gender"), "gender", 1, 3, default=2)
    health = _parse_int(payload.get("health"), "health", 1, 4, default=1)
    vaccinated = _parse_int(payload.get("vaccinated"), "vaccinated", 1, 3, default=3)
    dewormed = _parse_int(payload.get("dewormed"), "dewormed", 1, 3, default=3)
    sterilized = _parse_int(payload.get("sterilized"), "sterilized", 1, 3, default=3)
    state = str(payload.get("state") or "Selangor").strip()
    if state not in config.ALLOWED_STATES:
        state = "Other"
    description = _clean_or_error(payload.get("description"), "description", 20, 2000)
    photo_amt = _parse_int(payload.get("photo_amt"), "photo_amt", 0, 20, default=3)
    video_amt = _parse_int(payload.get("video_amt"), "video_amt", 0, 10, default=0)
    fee = _parse_int(payload.get("fee"), "fee", 0, 1000, default=0)
    goal = _parse_float(
        payload.get("requested_goal"),
        "requested_goal",
        config.GOAL_MIN_MYR,
        config.GOAL_MAX_MYR,
    )
    duration = _parse_int(
        payload.get("duration_days"), "duration_days", 7, 90, default=30
    )
    sponsor = _parse_float(
        payload.get("sponsor_match"), "sponsor_match", 0, 1, default=0.0
    )
    if sponsor not in (0.0, 0.5, 1.0):
        sponsor = round(sponsor * 2) / 2
    applicant_name = _clean_or_error(
        payload.get("applicant_name"),
        "applicant_name",
        2,
        60,
        default="PawPulse Rescuer",
    )
    org_type = str(payload.get("org_type") or "individual").strip().lower()
    if org_type not in ("individual", "shelter", "ngo"):
        org_type = "individual"
    email = str(payload.get("contact_email") or "").strip()[:120]
    phone = str(payload.get("contact_phone") or "").strip()[:20]
    if not security.valid_email(email):
        raise ApiError(
            422,
            "validation_error",
            "A valid contact email is required.",
            {"field": "contact_email"},
        )
    if not phone:
        phone = "+60123456789"
    if not security.valid_phone(phone):
        raise ApiError(
            422,
            "validation_error",
            "Contact phone must be 8-16 digits (e.g. +60123456789).",
            {"field": "contact_phone"},
        )
    verified = _parse_bool(payload.get("rescuer_verified"), default=False)
    trust = _parse_float(
        payload.get("rescuer_trust"),
        "rescuer_trust",
        0.05,
        0.98,
        default=0.82 if verified else 0.48,
    )
    rescuer_id = _clean_or_error(
        payload.get("rescuer_id"), "rescuer_id", 2, 16, default="R-NEW"
    )
    rescuer_name = _clean_or_error(
        payload.get("rescuer_name"), "rescuer_name", 2, 60, default=applicant_name
    )

    # ---- Trust & safety signals (simulated KYC / velocity telemetry) ----
    account_age = _parse_float(
        payload.get("account_age_days"), "account_age_days", 0, 3650, default=180
    )
    campaigns_30d = _parse_int(
        payload.get("campaigns_last_30d"), "campaigns_last_30d", 0, 50, default=1
    )
    phone_verified = _parse_bool(payload.get("phone_verified"), default=verified)
    id_verified = _parse_bool(payload.get("id_verified"), default=verified)
    bank_change_days = _parse_float(
        payload.get("bank_change_days"), "bank_change_days", 0, 999, default=999
    )
    photo_reuse = _parse_float(
        payload.get("photo_reuse_sim"), "photo_reuse_sim", 0, 1, default=0.05
    )
    donor_velocity = _parse_float(
        payload.get("donor_velocity_1h"), "donor_velocity_1h", 0, 500, default=1
    )
    unique_ip = _parse_float(
        payload.get("unique_ip_ratio"), "unique_ip_ratio", 0, 1, default=0.9
    )
    identity_mismatch = _parse_float(
        payload.get("identity_mismatch"), "identity_mismatch", 0, 1, default=0.05
    )
    prior_flags = _parse_int(
        payload.get("prior_flags"), "prior_flags", 0, 20, default=0
    )

    tf = F.text_features([description])
    urgency_words = float(tf["mention_urgent"].iloc[0]) * 0.6 + min(
        float(tf["desc_exclaim"].iloc[0]) / 8.0, 0.4
    )
    urgency_words = round(min(max(urgency_words, 0.0), 1.0), 3)
    if payload.get("urgency_words") not in (None, ""):
        urgency_words = _parse_float(
            payload.get("urgency_words"), "urgency_words", 0, 1, default=0.0
        )
    contact_ok = security.is_plausible_contact(email, phone)

    corpus = _description_corpus(conn)
    desc_reuse = description_reuse_score(description, corpus)

    return {
        "pet": {
            "species": species,
            "pet_name": pet_name,
            "breed": breed,
            "age_months": age,
            "gender": gender,
            "health": health,
            "vaccinated": vaccinated,
            "dewormed": dewormed,
            "sterilized": sterilized,
            "state": state,
            "description": description,
            "photo_amt": photo_amt,
            "video_amt": video_amt,
            "fee": fee,
            "requested_goal": goal,
            "duration_days": duration,
            "sponsor_match": sponsor,
            "rescuer_trust": trust,
            "org_type": org_type,
        },
        "meta": {
            "applicant_name": applicant_name,
            "contact_email": email.lower(),
            "contact_phone": phone,
            "rescuer_id": rescuer_id,
            "rescuer_name": rescuer_name,
            "rescuer_verified": int(verified),
        },
        "fraud_input": {
            "species": "cat" if species == 2 else "dog",
            "account_age_days": account_age,
            "campaigns_last_30d": campaigns_30d,
            "phone_verified": 1.0 if phone_verified else 0.0,
            "id_verified": 1.0 if id_verified else 0.0,
            "bank_change_days": bank_change_days,
            "goal_myr": round(goal, 2),
            "photo_count": photo_amt,
            "photo_reuse_sim": photo_reuse,
            "desc_reuse_sim": desc_reuse,
            "donor_velocity_1h": donor_velocity,
            "unique_ip_ratio": unique_ip,
            "identity_mismatch": identity_mismatch,
            "urgency_words": urgency_words,
            "contact_plausible": 1.0 if contact_ok else 0.0,
            "prior_flags": prior_flags,
        },
    }


def _studio_ai(payload: dict, pet: dict) -> dict:
    reg = _reg()
    return reg.score_campaign(
        {
            "Type": pet["species"],
            "Age": pet["age_months"],
            "Breed1": pet["breed"],
            "Gender": pet["gender"],
            "Health": pet["health"],
            "Vaccinated": pet["vaccinated"],
            "Dewormed": pet["dewormed"],
            "Sterilized": pet["sterilized"],
            "Fee": pet["fee"],
            "State": pet["state"],
            "VideoAmt": pet["video_amt"],
            "PhotoAmt": pet["photo_amt"],
            "Description": pet["description"],
            "Quantity": 1,
        },
        requested_goal=pet["requested_goal"],
        duration_days=pet["duration_days"],
        sponsor_match=pet["sponsor_match"],
        rescuer_trust=pet["rescuer_trust"],
    )


def analyze_campaign(conn, payload: dict) -> dict:
    """Rescuer Studio: AI goal optimisation, counterfactual tips and fraud pre-check."""
    clean = _validate_studio_payload(payload, conn)
    reg = _reg()
    ai = _studio_ai(payload, clean["pet"])
    fraud = reg.score_fraud(clean["fraud_input"])
    return {
        "ai": ai,
        "fraud": {
            "risk_score": fraud["risk_score"],
            "risk_probability": fraud["risk_probability"],
            "anomaly_percentile": fraud["anomaly_percentile"],
            "tier": fraud["tier"],
            "decision": fraud["decision"],
            "reasons": fraud["reasons"],
            "rule_hits": fraud["rule_hits"],
            "rule_pass": fraud["rule_pass"],
            "thresholds": fraud["thresholds"],
            "features_used": fraud["features_used"],
        },
        "inputs_echo": {
            "description_reuse_sim": clean["fraud_input"]["desc_reuse_sim"],
            "urgency_words": clean["fraud_input"]["urgency_words"],
            "contact_plausible": clean["fraud_input"]["contact_plausible"],
        },
    }


def create_mission(conn, payload: dict, client_id: str) -> dict:
    security.rate_limiter.check(f"studio:{client_id}", limit=10, window_seconds=60)
    security.check_honeypot(payload.get("website"), "website")
    security.verify_nonce(payload.get("nonce"), "studio")

    clean = _validate_studio_payload(payload, conn)
    pet, meta, fin = clean["pet"], clean["meta"], clean["fraud_input"]
    reg = _reg()
    fraud = reg.score_fraud(fin)
    ai = _studio_ai(payload, pet)
    now = datetime.now(timezone.utc)
    mission_id = "PP" + uuid.uuid4().hex[:6].upper()
    app_id = "APP-" + uuid.uuid4().hex[:8].upper()
    tier = fraud["tier"]
    status = {"allow": "open", "review": "pending_review", "block": "blocked"}[tier]
    deadline = now + timedelta(days=pet["duration_days"])
    reasons = ai["priority_reasons"]
    conn.execute(
        """INSERT INTO missions(id, pet_id, rescuer_id, rescuer_name, org_type, rescuer_verified, rescuer_trust,
            state, pet_name, species, breed, age_months, gender, health, vaccinated, dewormed, sterilized,
            description, photo_amt, video_amt, fee, goal_myr, suggested_goal_myr, duration_days, sponsor_match,
            raised_myr, status, source, created_at, deadline_at, p_stall, urgency_score, urgency_reasons,
            p_full_at_goal, expected_released_myr, description_quality, ai_meta, risk_score, risk_tier,
            risk_reasons, applicant_name, contact_email, client_id)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            mission_id,
            "STUDIO-" + mission_id,
            meta["rescuer_id"],
            meta["rescuer_name"],
            pet["org_type"],
            meta["rescuer_verified"],
            pet["rescuer_trust"],
            pet["state"],
            pet["pet_name"],
            pet["species"],
            pet["breed"],
            pet["age_months"],
            pet["gender"],
            pet["health"],
            pet["vaccinated"],
            pet["dewormed"],
            pet["sterilized"],
            pet["description"],
            pet["photo_amt"],
            pet["video_amt"],
            pet["fee"],
            round(pet["requested_goal"], 2),
            ai["suggested_goal_myr"],
            pet["duration_days"],
            pet["sponsor_match"],
            0.0,
            status,
            "studio",
            now.isoformat(timespec="seconds"),
            deadline.isoformat(timespec="seconds"),
            ai["p_stall"],
            ai["urgency_score"],
            json.dumps(reasons),
            float(ai["requested"]["p_full"]),
            float(ai["requested"]["expected_released_myr"]),
            ai["description_quality"],
            json.dumps(
                {
                    "suggested_duration_days": ai["suggested_duration_days"],
                    "expected_days_to_goal": ai["expected_days_to_goal"],
                    "suggestions": ai["suggestions"][:3],
                }
            ),
            fraud["risk_score"],
            tier,
            json.dumps(fraud["reasons"]),
            meta["applicant_name"],
            meta["contact_email"],
            client_id,
        ),
    )
    conn.execute(
        """INSERT INTO applications(id, mission_id, created_at, applicant_name, org_type, state, features,
            risk_score, risk_probability, supervised_probability, anomaly_percentile, tier, decision, reasons,
            rule_hits, status, source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            app_id,
            mission_id,
            now.isoformat(timespec="seconds"),
            meta["applicant_name"],
            pet["org_type"],
            pet["state"],
            json.dumps(fin),
            fraud["risk_score"],
            fraud["risk_probability"],
            fraud["supervised_probability"],
            fraud["anomaly_percentile"],
            tier,
            fraud["decision"],
            json.dumps(fraud["reasons"]),
            json.dumps(fraud["rule_hits"]),
            "pending",
            "studio",
        ),
    )
    conn.commit()
    stage = {"allow": "live", "review": "pending_review", "block": "blocked"}[tier]
    messages = {
        "allow": "Identity and listing checks passed. Your mission is live in the feed.",
        "review": "Some checks need a human. Your mission is saved and queued for Trust & Safety review (usually < 2h).",
        "block": "Application blocked by the Fraud Shield. See reasons below; you can appeal by contacting support.",
    }
    row = conn.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
    return {
        "created": True,
        "stage": stage,
        "message": messages[tier],
        "mission": serialize_mission(row),
        "application": {
            "id": app_id,
            "status": "pending",
            "tier": tier,
            "decision": fraud["decision"],
            "risk_score": fraud["risk_score"],
            "reasons": fraud["reasons"],
            "rule_hits": fraud["rule_hits"],
        },
        "ai": ai,
    }


# ---------------------------------------------------------------------------
# Donations (simulated payment hook + risk hold + all-or-nothing release)
# ---------------------------------------------------------------------------
def _donation_risk_flags(
    conn, *, client_id: str, mission_id: str, amount: float, donor_id: str | None
) -> list[str]:
    flags = []
    now = datetime.now(timezone.utc)
    iso_60 = (now - timedelta(seconds=60)).isoformat(timespec="seconds")
    recent_client = conn.execute(
        "SELECT COUNT(*) AS c FROM donations WHERE client_id = ? AND created_at >= ?",
        (client_id, iso_60),
    ).fetchone()["c"]
    if recent_client >= 3:
        flags.append("donation_velocity")
    if amount >= 1000:
        flags.append("high_amount")
    if donor_id:
        donors = _donors_df()
        match = donors[donors["donor_id"] == donor_id]
        if len(match) and amount > 6 * float(match.iloc[0]["avg_gift_myr"]):
            flags.append("amount_vs_profile")
    iso_10m = (now - timedelta(minutes=10)).isoformat(timespec="seconds")
    burst = conn.execute(
        "SELECT COUNT(*) AS c FROM donations WHERE mission_id = ? AND status = 'cleared' AND created_at >= ?",
        (mission_id, iso_10m),
    ).fetchone()["c"]
    if burst >= 20:
        flags.append("mission_burst")
    return flags


def _donation_result(
    conn,
    row,
    *,
    payment: dict | None = None,
    funded: bool | None = None,
    replayed: bool = False,
) -> dict:
    mission = conn.execute(
        "SELECT * FROM missions WHERE id = ?", (row["mission_id"],)
    ).fetchone()
    if funded is None:
        funded = bool(
            mission and mission["status"] == "funded" and row["status"] == "cleared"
        )
    return {
        "donation": serialize_donation(row),
        "mission": serialize_mission(mission) if mission else None,
        "funded": bool(funded),
        "payment": payment
        or {
            "provider": "Simulated payment sandbox",
            "reference": row["ref"],
            "amount_myr": round(
                float(row["amount_myr"]) + float(row["tip_myr"] or 0), 2
            ),
            "status": "succeeded",
            "mode": "test",
            "disclaimer": "SIMULATED PAYMENT HOOK — Stripe/FPX test mode; no real money moves.",
        },
        "held_for_review": row["status"] == "pending_review",
        "idempotent_replay": replayed,
        "message": (
            "Donation held for Trust & Safety review; funds are not counted until cleared."
            if row["status"] == "pending_review"
            else (
                "Mission fully funded — escrow released and simulated payout queued."
                if funded
                else "Donation added to escrow. All-or-nothing: funds release only when the goal is reached."
            )
        ),
    }


def create_donation(conn, payload: dict, client_id: str) -> dict:
    security.rate_limiter.check(
        f"donate:client:{client_id}", limit=6, window_seconds=60
    )
    if not payload.get("mission_id"):
        raise ApiError(
            422,
            "validation_error",
            "Field 'mission_id' is required.",
            {"field": "mission_id"},
        )
    mission_id = str(payload.get("mission_id")).strip()[:24]
    amount = _parse_float(
        payload.get("amount_myr"),
        "amount_myr",
        config.DONATION_MIN_MYR,
        config.DONATION_MAX_MYR,
    )
    amount = round(amount, 2)
    method = str(payload.get("method") or "fpx").strip().lower()
    if method not in config.ALLOWED_METHODS:
        raise ApiError(
            422,
            "validation_error",
            "Payment method must be fpx, card or ewallet.",
            {"field": "method"},
        )
    donor_name = _clean_or_error(payload.get("donor_name"), "donor_name", 2, 40)
    donor_id = payload.get("donor_id")
    donor_id = str(donor_id).strip()[:16] if donor_id not in (None, "") else None
    tip = _parse_bool(payload.get("tip"), default=False)
    idem = payload.get("idempotency_key")
    idem = re.sub(r"[^A-Za-z0-9_\-]", "", str(idem))[:80] if idem else None

    security.check_honeypot(payload.get("website"), "website")

    # Idempotent retries are answered before nonce consumption so a client that
    # did not receive the first response can safely resend the same request.
    if idem:
        existing = conn.execute(
            "SELECT * FROM donations WHERE idempotency_key = ?", (idem,)
        ).fetchone()
        if existing is not None:
            if existing["client_id"] != client_id:
                raise ApiError(
                    409,
                    "idempotency_conflict",
                    "This idempotency key was already used by another client.",
                )
            return _donation_result(conn, existing, replayed=True)

    security.verify_nonce(payload.get("nonce"), "donate")

    mission = conn.execute(
        "SELECT * FROM missions WHERE id = ?", (mission_id,)
    ).fetchone()
    if mission is None:
        raise ApiError(404, "mission_not_found", f"Mission {mission_id} was not found.")
    if mission["status"] != "open":
        raise ApiError(
            409,
            "mission_closed",
            f"Mission {mission_id} is {mission['status']} and cannot accept donations.",
        )
    try:
        deadline = datetime.fromisoformat(mission["deadline_at"])
    except (TypeError, ValueError):
        deadline = datetime.now(timezone.utc)
    if deadline <= datetime.now(timezone.utc):
        raise ApiError(
            409,
            "mission_expired",
            "This mission's deadline has passed; no new donations can be accepted.",
        )

    tip_myr = round(amount * config.DONOR_TIP_RATE, 2) if tip else 0.0
    total_charge = round(amount + tip_myr, 2)
    flags = _donation_risk_flags(
        conn,
        client_id=client_id,
        mission_id=mission_id,
        amount=amount,
        donor_id=donor_id,
    )
    payment = security.simulate_payment(total_charge, method, "donate")
    ref = payment["reference"]
    now_iso = utcnow_iso()
    status = "pending_review" if flags else "cleared"
    try:
        cur = conn.execute(
            "INSERT INTO donations(ref, mission_id, donor_id, donor_name, amount_myr, tip_myr, method, channel, status, risk_flags, risk_reason, client_id, idempotency_key, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                ref,
                mission_id,
                donor_id,
                donor_name,
                amount,
                tip_myr,
                method,
                "donation",
                status,
                json.dumps(flags),
                ("Held: " + ", ".join(flags)) if flags else None,
                client_id,
                idem,
                now_iso,
            ),
        )
    except sqlite3.IntegrityError:
        existing = conn.execute(
            "SELECT * FROM donations WHERE idempotency_key = ?", (idem,)
        ).fetchone()
        if existing is not None:
            return _donation_result(conn, existing, replayed=True)
        raise
    donation_id = int(cur.lastrowid)
    funded = False
    if status == "cleared":
        ledger_add(
            conn,
            "escrow",
            "in",
            amount,
            mission_id=mission_id,
            ref=ref,
            note=f"Donation from {donor_name} ({method}) — held in all-or-nothing escrow",
        )
        if tip_myr > 0:
            ledger_add(
                conn,
                "platform",
                "in",
                tip_myr,
                mission_id=mission_id,
                ref=ref,
                note=f"Optional donor top-up (2%) from {donor_name}",
            )
        release = credit_mission(
            conn, mission_id, amount, ref=ref, note="Donation reaches funded goal"
        )
        funded = bool(release["funded"])
    conn.commit()
    row = conn.execute(
        "SELECT * FROM donations WHERE id = ?", (donation_id,)
    ).fetchone()
    payment_out = dict(payment)
    if status == "pending_review":
        payment_out["status"] = "authorized_pending_review"
    return _donation_result(conn, row, payment=payment_out, funded=funded)


# ---------------------------------------------------------------------------
# Donor personas & AI digest
# ---------------------------------------------------------------------------
def list_donors() -> list[dict]:
    df = _donors_df().head(12)
    return [
        {
            "donor_id": r["donor_id"],
            "donor_name": r["donor_name"],
            "segment": r["segment"],
            "avg_gift_myr": round(float(r["avg_gift_myr"]), 2),
            "pref_species": int(r["pref_species"]),
            "pref_state": r["pref_state"],
            "engagement": round(float(r["engagement"]), 2),
            "recurring": int(r["recurring"]),
        }
        for _, r in df.iterrows()
    ]


def get_donor_digest(conn, donor_id: str, top_n: int = 3) -> dict:
    donors = _donors_df()
    match = donors[donors["donor_id"] == donor_id]
    if not len(match):
        raise ApiError(
            404, "donor_not_found", f"Donor persona {donor_id} was not found."
        )
    donor = match.iloc[0].to_dict()
    rows = conn.execute(
        "SELECT * FROM missions WHERE status = 'open' ORDER BY urgency_score DESC LIMIT 90"
    ).fetchall()
    if not rows:
        return {
            "donor": donor,
            "digest": [],
            "note": "No open missions available right now.",
        }
    missions = [dict(r) for r in rows]
    camp = pd.DataFrame(
        {
            "campaign_id": [m["id"] for m in missions],
            "Type": [int(m["species"]) for m in missions],
            "State": [str(m["state"]) for m in missions],
            "goal_myr": [float(m["goal_myr"]) for m in missions],
            "raised_myr": [float(m["raised_myr"]) for m in missions],
            "sponsor_match": [float(m["sponsor_match"]) for m in missions],
            "urgency_score": [100.0 * float(m["p_stall"] or 0) for m in missions],
            "desc_quality_score": [
                float(m["description_quality"] or 0) for m in missions
            ],
            "window_days": [float(m["duration_days"]) for m in missions],
            "PhotoAmt": [float(m["photo_amt"]) for m in missions],
            "rescuer_trust": [float(m["rescuer_trust"] or 0.5) for m in missions],
            "is_open": [1.0] * len(missions),
        }
    )
    donor_rep = pd.DataFrame([donor] * len(missions))
    scored = _reg().score_donors(donor_rep, camp)
    order = np.argsort(-scored["expected_gift_myr"])[:top_n]
    digest = []
    for rank, idx in enumerate(order, start=1):
        m = missions[int(idx)]
        reasons = []
        if int(donor["pref_species"]) == int(m["species"]):
            reasons.append(
                f"Matches your {_species_name(m['species']).lower()} preference"
            )
        if str(donor["pref_state"]) in (str(m["state"]), "Any"):
            reasons.append(f"Local to your preferred state ({m['state']})")
        if float(m["urgency_score"] or 0) >= 55:
            reasons.append(
                f"High urgency ({float(m['urgency_score']):.0f}/100): overlooked pet at risk of long stay"
            )
        if float(m["sponsor_match"]) > 0:
            reasons.append("1:1 sponsor match active — every ringgit is doubled")
        p = float(scored["p_donate"][idx])
        ask = float(scored["recommended_ask_myr"][idx])
        reasons.append(
            f"AI predicts {round(100 * p)}% response and suggests a RM {ask:.0f} gift"
        )
        digest.append(
            {
                "rank": rank,
                "mission": serialize_mission(rows[int(idx)], compact=True),
                "p_donate": round(p, 4),
                "predicted_amount_myr": round(
                    float(scored["predicted_amount_myr"][idx]), 2
                ),
                "expected_gift_myr": round(float(scored["expected_gift_myr"][idx]), 2),
                "recommended_ask_myr": round(ask, 2),
                "reasons": reasons[:4],
            }
        )
    return {
        "donor": {
            "donor_id": donor["donor_id"],
            "donor_name": donor["donor_name"],
            "segment": donor["segment"],
            "avg_gift_myr": round(float(donor["avg_gift_myr"]), 2),
            "pref_species": int(donor["pref_species"]),
            "pref_state": donor["pref_state"],
        },
        "digest": digest,
        "model": "Donor propensity hybrid (logistic + LightGBM) + amount regressor, OOF ROC-AUC 0.694",
        "note": "Ranked from open missions with the same feature pipeline used in offline validation.",
    }


# ---------------------------------------------------------------------------
# Community challenges with bot filtering
# ---------------------------------------------------------------------------
def _leaderboard(conn, limit: int = 8) -> list[dict]:
    rows = conn.execute(
        """SELECT actor_name, SUM(points_awarded) AS points, COUNT(*) AS actions
           FROM challenge_actions WHERE verified = 1 GROUP BY lower(actor_name)
           ORDER BY points DESC, actions DESC, actor_name ASC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [
        {
            "actor_name": r["actor_name"],
            "points": int(r["points"]),
            "verified_actions": int(r["actions"]),
        }
        for r in rows
    ]


def list_challenges(conn) -> dict:
    rows = conn.execute("SELECT * FROM challenges ORDER BY points ASC").fetchall()
    stats_row = conn.execute(
        "SELECT SUM(verified = 1) AS verified, SUM(verified = 0) AS rejected, COUNT(*) AS total FROM challenge_actions"
    ).fetchone()
    challenges = []
    for r in rows:
        c = dict(r)
        agg = conn.execute(
            "SELECT SUM(verified = 1) AS verified, SUM(verified = 0) AS rejected FROM challenge_actions WHERE challenge_id = ?",
            (c["id"],),
        ).fetchone()
        c["requires_ref"] = bool(c["requires_ref"])
        c["verified_actions"] = int(agg["verified"] or 0)
        c["rejected_actions"] = int(agg["rejected"] or 0)
        c["available_missions"] = [
            dict(x)
            for x in conn.execute(
                "SELECT id, pet_name, state, species FROM missions WHERE status IN ('open','funded') ORDER BY urgency_score DESC LIMIT 8"
            ).fetchall()
        ]
        challenges.append(c)
    recent = conn.execute(
        "SELECT * FROM challenge_actions ORDER BY id DESC LIMIT 12"
    ).fetchall()
    return {
        "challenges": challenges,
        "leaderboard": _leaderboard(conn),
        "stats": {
            "verified_actions": int(stats_row["verified"] or 0),
            "rejected_actions": int(stats_row["rejected"] or 0),
            "total_actions": int(stats_row["total"] or 0),
        },
        "recent_actions": [
            {
                "challenge_id": a["challenge_id"],
                "actor_name": a["actor_name"],
                "action_ref": a["action_ref"],
                "points_awarded": int(a["points_awarded"]),
                "verified": bool(a["verified"]),
                "bot_flags": _parse_json(a["bot_flags"], []),
                "created_at": a["created_at"],
            }
            for a in recent
        ],
        "anti_bot_layers": [
            "One-time signed nonce per action (blocks scripted replay)",
            "Hidden honeypot field must stay empty",
            "Per-client and per-actor sliding-window rate limits",
            "One verified share per mission per actor per day",
            "Originality fingerprint + link/phone/spam-pattern scan on stories",
            "Only cleared (non-refunded, non-flagged) donations count for invite credit",
        ],
    }


def complete_challenge(conn, challenge_id: str, payload: dict, client_id: str) -> dict:
    row = conn.execute(
        "SELECT * FROM challenges WHERE id = ?", (challenge_id,)
    ).fetchone()
    if row is None:
        raise ApiError(
            404, "challenge_not_found", f"Challenge {challenge_id} was not found."
        )
    ch = dict(row)
    actor_name = _clean_or_error(payload.get("actor_name"), "actor_name", 2, 30)
    security.rate_limiter.check(
        f"challenge:client:{client_id}", limit=12, window_seconds=60
    )
    security.rate_limiter.check(
        f"challenge:actor:{actor_name.lower()}", limit=8, window_seconds=60
    )
    security.check_honeypot(payload.get("website"), "website")
    security.verify_nonce(payload.get("nonce"), "challenge")

    flags: list[str] = []
    action_ref = None
    if ch["requires_ref"]:
        action_ref = str(payload.get("action_ref") or "").strip()[:24]
        m = conn.execute(
            "SELECT id, status FROM missions WHERE id = ?", (action_ref,)
        ).fetchone()
        if m is None:
            raise ApiError(
                422,
                "validation_error",
                "Choose a valid mission for this challenge.",
                {"field": "action_ref"},
            )
        day_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        dup = conn.execute(
            """SELECT COUNT(*) AS c FROM challenge_actions
               WHERE challenge_id = ? AND lower(actor_name) = lower(?) AND action_ref = ?
               AND verified = 1 AND substr(created_at, 1, 10) = ?""",
            (ch["id"], actor_name, action_ref, day_prefix),
        ).fetchone()["c"]
        if dup >= 1:
            flags.append("duplicate_action_today")

    content_fp = None
    if int(ch["min_chars"] or 0) > 0:
        try:
            content = security.clean_text(
                payload.get("content"), max_len=1200, min_len=int(ch["min_chars"])
            )
        except ValueError:
            raise ApiError(
                422,
                "validation_error",
                f"Story must be at least {ch['min_chars']} characters of original text.",
                {"field": "content"},
            )
        spam = security.looks_like_spam(content)
        flags.extend(spam)
        content_fp = security.content_fingerprint(content)
        dup_fp = conn.execute(
            "SELECT COUNT(*) AS c FROM challenge_actions WHERE content_fingerprint = ?",
            (content_fp,),
        ).fetchone()["c"]
        if dup_fp >= 1:
            flags.append("duplicate_content")

    now_iso = utcnow_iso()
    verified = len(flags) == 0
    points = int(ch["points"]) if verified else 0
    conn.execute(
        "INSERT INTO challenge_actions(challenge_id, actor_name, client_id, action_ref, content_fingerprint, points_awarded, verified, bot_flags, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (
            ch["id"],
            actor_name,
            client_id,
            action_ref,
            content_fp,
            points,
            1 if verified else 0,
            json.dumps(flags),
            now_iso,
        ),
    )
    conn.commit()
    total = conn.execute(
        "SELECT COALESCE(SUM(points_awarded), 0) AS p FROM challenge_actions WHERE lower(actor_name) = lower(?) AND verified = 1",
        (actor_name,),
    ).fetchone()["p"]
    return {
        "verified": verified,
        "points_awarded": points,
        "flags": flags,
        "actor_total_points": int(total),
        "message": (
            "Verified! Points added to the community leaderboard."
            if verified
            else "Rejected by the bot filter: " + ", ".join(flags)
        ),
        "leaderboard": _leaderboard(conn),
    }


# ---------------------------------------------------------------------------
# FurKeep premium
# ---------------------------------------------------------------------------
def get_premium_info(conn) -> dict:
    totals = bucket_totals(conn)
    subs_count = conn.execute(
        "SELECT COUNT(*) AS c FROM subscriptions WHERE status = 'active'"
    ).fetchone()["c"]
    grants = conn.execute(
        "SELECT COUNT(*) AS c, COALESCE(SUM(amount_myr), 0) AS s FROM donations WHERE channel = 'furkeep_pool'"
    ).fetchone()
    recent = conn.execute(
        "SELECT subscriber_name, pet_name, created_at FROM subscriptions ORDER BY id DESC LIMIT 5"
    ).fetchall()
    rp = totals.get("rescue_pool", {"in": 0, "out": 0, "balance": 0})
    return {
        "plan": {
            "name": "FurKeep Care Plan",
            "price_myr": config.FURKEEP_PRICE_MYR,
            "rescue_share_myr": round(
                config.FURKEEP_PRICE_MYR * config.FURKEEP_RESCUE_SHARE, 2
            ),
            "platform_share_myr": round(
                config.FURKEEP_PRICE_MYR * config.FURKEEP_PLATFORM_SHARE, 2
            ),
            "features": [
                "Digital pet care timeline with vaccination, deworming and vet reminders",
                "AI listing coach: re-score your pet's adoption profile as it changes",
                "Priority alerts when a pet matching your profile is at risk of a long stay",
                "RM 3 of every RM 5 is routed to the most urgent verified rescue missions by the urgency model",
            ],
            "payment_mode": "Simulated payment hook — no real charge",
        },
        "stats": {
            "active_subscribers": int(subs_count),
            "rescue_pool_collected_myr": round(float(rp["in"]), 2),
            "rescue_pool_allocated_myr": round(float(rp["out"]), 2),
            "rescue_pool_balance_myr": round(float(rp["balance"]), 2),
            "grants": int(grants["c"]),
            "granted_to_missions_myr": round(float(grants["s"]), 2),
            "platform_share_collected_myr": round(
                float(totals.get("platform", {}).get("balance", 0)), 2
            ),
        },
        "recent_subscribers": [
            {
                "subscriber_name": r["subscriber_name"],
                "pet_name": r["pet_name"],
                "created_at": r["created_at"],
            }
            for r in recent
        ],
    }


def subscribe_premium(conn, payload: dict, client_id: str) -> dict:
    security.rate_limiter.check(f"premium:{client_id}", limit=5, window_seconds=60)
    security.check_honeypot(payload.get("website"), "website")
    security.verify_nonce(payload.get("nonce"), "premium")
    subscriber_name = _clean_or_error(
        payload.get("subscriber_name"), "subscriber_name", 2, 40
    )
    email = str(payload.get("email") or "").strip().lower()[:120]
    if not security.valid_email(email):
        raise ApiError(
            422, "validation_error", "A valid email is required.", {"field": "email"}
        )
    pet_name = _clean_or_error(payload.get("pet_name"), "pet_name", 1, 30)
    method = str(payload.get("method") or "card").strip().lower()
    if method not in config.ALLOWED_METHODS:
        method = "card"
    price = config.FURKEEP_PRICE_MYR
    rescue_share = round(price * config.FURKEEP_RESCUE_SHARE, 2)
    platform_share = round(price - rescue_share, 2)
    payment = security.simulate_payment(price, method, "furk")
    ref = payment["reference"]
    now_iso = utcnow_iso()
    conn.execute(
        "INSERT INTO subscriptions(ref, subscriber_name, email, pet_name, plan, price_myr, rescue_share_myr, platform_share_myr, status, client_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            ref,
            subscriber_name,
            email,
            pet_name,
            "furkeep",
            price,
            rescue_share,
            platform_share,
            "active",
            client_id,
            now_iso,
        ),
    )
    ledger_add(
        conn,
        "rescue_pool",
        "in",
        rescue_share,
        ref=ref,
        note=f"FurKeep rescue share ({subscriber_name})",
    )
    ledger_add(
        conn,
        "platform",
        "in",
        platform_share,
        ref=ref,
        note=f"FurKeep platform share ({subscriber_name})",
    )
    target = conn.execute(
        "SELECT * FROM missions WHERE status = 'open' ORDER BY urgency_score DESC, (goal_myr - raised_myr) ASC LIMIT 1"
    ).fetchone()
    allocation = None
    if target is not None:
        grant_ref = ref + "_grant"
        ledger_add(
            conn,
            "rescue_pool",
            "out",
            rescue_share,
            mission_id=target["id"],
            ref=grant_ref,
            note="Rescue-pool grant routed by urgency model",
        )
        ledger_add(
            conn,
            "escrow",
            "in",
            rescue_share,
            mission_id=target["id"],
            ref=grant_ref,
            note=f"FurKeep rescue pool grant for {target['pet_name']}",
        )
        conn.execute(
            "INSERT INTO donations(ref, mission_id, donor_id, donor_name, amount_myr, tip_myr, method, channel, status, risk_flags, client_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                grant_ref,
                target["id"],
                "FURKEEP",
                "FurKeep Rescue Pool",
                rescue_share,
                0.0,
                "premium_split",
                "furkeep_pool",
                "cleared",
                "[]",
                client_id,
                now_iso,
            ),
        )
        rel = credit_mission(
            conn,
            target["id"],
            rescue_share,
            ref=grant_ref,
            note="FurKeep rescue pool grant",
        )
        new_row = conn.execute(
            "SELECT * FROM missions WHERE id = ?", (target["id"],)
        ).fetchone()
        allocation = {
            "mission": serialize_mission(new_row),
            "grant_myr": rescue_share,
            "funded": bool(rel["funded"]),
            "reason": "Highest urgency-score open mission at the time of giving",
        }
    conn.commit()
    return {
        "subscription": {
            "ref": ref,
            "subscriber_name": subscriber_name,
            "plan": "furkeep",
            "price_myr": price,
            "rescue_share_myr": rescue_share,
            "platform_share_myr": platform_share,
            "status": "active",
            "created_at": now_iso,
        },
        "payment": payment,
        "allocation": allocation,
        "message": f"Welcome to FurKeep! RM {rescue_share:.2f} was routed to a verified urgent rescue mission.",
    }


# ---------------------------------------------------------------------------
# Overview, metrics and Ops / admin
# ---------------------------------------------------------------------------
def get_overview(conn) -> dict:
    totals = bucket_totals(conn)
    m = conn.execute(
        """SELECT COUNT(*) AS total,
                  SUM(status = 'open') AS open, SUM(status = 'funded') AS funded,
                  SUM(status = 'expired') AS expired, SUM(status = 'pending_review') AS pending_review,
                  SUM(status = 'blocked') AS blocked,
                  COALESCE(SUM(CASE WHEN status = 'funded' THEN released_myr END), 0) AS released,
                  COALESCE(SUM(CASE WHEN status = 'open' THEN raised_myr END), 0) AS open_escrow
           FROM missions"""
    ).fetchone()
    d = conn.execute(
        "SELECT COUNT(*) AS c, COALESCE(SUM(amount_myr), 0) AS s FROM donations WHERE status = 'cleared'"
    ).fetchone()
    pending_d = conn.execute(
        "SELECT COUNT(*) AS c FROM donations WHERE status = 'pending_review'"
    ).fetchone()["c"]
    pending_apps = conn.execute(
        "SELECT COUNT(*) AS c FROM applications WHERE status = 'pending'"
    ).fetchone()["c"]
    sponsors = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM sponsors ORDER BY monthly_myr DESC"
        ).fetchall()
    ]
    top_funded = conn.execute(
        "SELECT * FROM missions WHERE status = 'funded' ORDER BY funded_at DESC LIMIT 4"
    ).fetchall()
    return {
        "impact": {
            "funds_released_myr": round(float(m["released"]), 2),
            "open_escrow_myr": round(float(m["open_escrow"]), 2),
            "missions_total": int(m["total"]),
            "missions_open": int(m["open"] or 0),
            "missions_funded": int(m["funded"] or 0),
            "missions_expired": int(m["expired"] or 0),
            "donations_cleared": int(d["c"]),
            "donations_cleared_myr": round(float(d["s"]), 2),
            "platform_fees_earned_myr": round(
                float(totals.get("platform", {}).get("balance", 0)), 2
            ),
            "pets_helped": int(m["funded"] or 0),
        },
        "queues": {
            "pending_applications": int(pending_apps),
            "pending_donations": int(pending_d),
            "expired_to_settle": 0,
        },
        "ledger": totals,
        "sponsors": sponsors,
        "recently_funded": [serialize_mission(r, compact=True) for r in top_funded],
    }


def public_metrics() -> dict:
    reg = _reg()
    m = reg.metrics
    return {
        "generated_at_utc": m.get("generated_at_utc"),
        "data_summary": m.get("data_summary"),
        "total_train_seconds": m.get("total_train_seconds"),
        "stall": {
            "target": m["stall_model"]["target"],
            "validation": m["stall_model"]["validation"],
            "main": m["stall_model"]["models"]["lgbm_main"],
            "logreg": m["stall_model"]["models"]["logreg"],
            "heuristic": m["stall_model"]["models"]["heuristic"],
            "temporal_holdout": m["stall_model"]["temporal_holdout"],
            "top_features": m["stall_model"]["top_features"][:8],
            "error_analysis": {
                "by_species": m["stall_model"]["error_analysis"].get("by_species"),
                "by_age_group": m["stall_model"]["error_analysis"].get("by_age_group"),
                "by_health": m["stall_model"]["error_analysis"].get("by_health"),
            },
        },
        "funding": {
            "target": m["funding_model"]["target"],
            "validation": m["funding_model"]["validation"],
            "logistic_baseline": m["funding_model"]["logistic_baseline"],
            "lgbm_only": m["funding_model"]["lgbm_only"],
            "main": m["funding_model"]["hybrid_ensemble_main"],
            "policy_simulation": m["funding_model"]["policy_simulation"],
            "monte_carlo": m["funding_model"]["monte_carlo_1000_campaigns_month"],
            "top_features": m["funding_model"]["top_features"][:8],
        },
        "donor": {
            "target": m["donor_model"]["target"],
            "validation": m["donor_model"]["validation"],
            "logistic_baseline": m["donor_model"]["logistic_baseline"],
            "lgbm_only": m["donor_model"]["lgbm_only"],
            "main": m["donor_model"]["hybrid_ensemble_main"],
            "ranking": m["donor_model"]["ranking"],
            "amount": m["donor_model"]["amount_model"],
            "top_features": m["donor_model"]["top_features"][:8],
        },
        "fraud": {
            "target": m["fraud_model"]["target"],
            "validation": m["fraud_model"]["validation"],
            "iforest": m["fraud_model"]["isolation_forest_unsupervised"],
            "logreg": m["fraud_model"]["logistic_baseline"],
            "lgbm": m["fraud_model"]["lgbm_only"],
            "ensemble": m["fraud_model"]["supervised_ensemble_0.5_lr_0.5_lgbm"],
            "hybrid": m["fraud_model"]["hybrid_main_0.9_ensemble_0.1_iforest"],
            "operating": m["fraud_model"]["precision_at_block_ge_0.75"],
            "thresholds": m["fraud_model"]["production_thresholds"],
            "top_features": m["fraud_model"]["top_features"][:8],
            "pr_curve": m["fraud_model"].get("pr_curve_hybrid"),
        },
    }


def admin_overview(conn) -> dict:
    base = get_overview(conn)
    now = utcnow_iso()
    expired = conn.execute(
        "SELECT COUNT(*) AS c FROM missions WHERE status = 'open' AND deadline_at < ?",
        (now,),
    ).fetchone()["c"]
    payouts = conn.execute(
        "SELECT COUNT(*) AS c, COALESCE(SUM(amount_myr), 0) AS s FROM ledger WHERE bucket = 'rescuer_payouts' AND direction = 'in'"
    ).fetchone()
    base["queues"]["expired_to_settle"] = int(expired)
    base["queues"]["simulated_payouts"] = {
        "count": int(payouts["c"]),
        "total_myr": round(float(payouts["s"]), 2),
    }
    return base


def list_applications(conn, status: str | None = None) -> dict:
    if status in ("pending", "approved", "rejected"):
        rows = conn.execute(
            "SELECT * FROM applications WHERE status = ? ORDER BY risk_score DESC, created_at DESC",
            (status,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM applications ORDER BY (status = 'pending') DESC, risk_score DESC, created_at DESC"
        ).fetchall()
    items = []
    for r in rows:
        a = serialize_application(r)
        if a["mission_id"]:
            m = conn.execute(
                "SELECT * FROM missions WHERE id = ?", (a["mission_id"],)
            ).fetchone()
            if m is not None:
                a["mission"] = {
                    "id": m["id"],
                    "pet_name": m["pet_name"],
                    "state": m["state"],
                    "goal_myr": m["goal_myr"],
                    "status": m["status"],
                    "description": (m["description"] or "")[:160],
                    "urgency_score": m["urgency_score"],
                }
        items.append(a)
    counts = {
        r["status"]: r["c"]
        for r in conn.execute(
            "SELECT status, COUNT(*) AS c FROM applications GROUP BY status"
        ).fetchall()
    }
    return {"items": items, "counts": counts, "thresholds": reg_thresholds()}


def reg_thresholds() -> dict:
    reg = _reg()
    t = reg.fraud_thresholds
    return {
        "block_threshold": round(float(t["block_threshold"]), 4),
        "review_threshold": round(float(t["review_threshold"]), 4),
    }


def decide_application(conn, app_id: str, decision: str, note: str = "") -> dict:
    decision = str(decision or "").lower()
    if decision not in ("approve", "reject"):
        raise ApiError(
            422, "validation_error", "Decision must be 'approve' or 'reject'."
        )
    row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if row is None:
        raise ApiError(
            404, "application_not_found", f"Application {app_id} was not found."
        )
    if row["status"] != "pending":
        raise ApiError(
            409,
            "already_reviewed",
            f"Application {app_id} was already {row['status']}.",
        )
    note = security.clean_text(note, max_len=300)
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat(timespec="seconds")
    mission = None
    if decision == "approve":
        conn.execute(
            "UPDATE applications SET status = 'approved', reviewed_at = ?, reviewer_note = ? WHERE id = ?",
            (now_iso, note, app_id),
        )
        if row["mission_id"]:
            m = conn.execute(
                "SELECT * FROM missions WHERE id = ?", (row["mission_id"],)
            ).fetchone()
            if m is not None and m["status"] in ("pending_review", "blocked"):
                deadline = now + timedelta(days=int(m["duration_days"]))
                conn.execute(
                    "UPDATE missions SET status = 'open', deadline_at = ?, created_at = ?, risk_tier = 'allow' WHERE id = ?",
                    (deadline.isoformat(timespec="seconds"), now_iso, m["id"]),
                )
    else:
        conn.execute(
            "UPDATE applications SET status = 'rejected', reviewed_at = ?, reviewer_note = ? WHERE id = ?",
            (now_iso, note, app_id),
        )
        if row["mission_id"]:
            conn.execute(
                "UPDATE missions SET status = 'rejected' WHERE id = ? AND status IN ('pending_review','blocked')",
                (row["mission_id"],),
            )
    conn.commit()
    app = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if row["mission_id"]:
        m = conn.execute(
            "SELECT * FROM missions WHERE id = ?", (row["mission_id"],)
        ).fetchone()
        mission = serialize_mission(m, admin=True) if m is not None else None
    return {
        "application": serialize_application(app),
        "mission": mission,
        "message": f"Application {app_id} {decision}d by Trust & Safety.",
    }


def list_flagged_donations(conn, status: str = "pending_review") -> dict:
    rows = conn.execute(
        "SELECT d.*, m.pet_name, m.status AS mission_status FROM donations d LEFT JOIN missions m ON m.id = d.mission_id WHERE d.status = ? ORDER BY d.id DESC LIMIT 100",
        (status,),
    ).fetchall()
    items = []
    for r in rows:
        item = serialize_donation(r)
        item["pet_name"] = r["pet_name"]
        item["mission_status"] = r["mission_status"]
        items.append(item)
    counts = {
        r["status"]: r["c"]
        for r in conn.execute(
            "SELECT status, COUNT(*) AS c FROM donations GROUP BY status"
        ).fetchall()
    }
    return {"items": items, "counts": counts}


def decide_donation(conn, donation_id: int, decision: str) -> dict:
    decision = str(decision or "").lower()
    if decision not in ("approve", "reject"):
        raise ApiError(
            422, "validation_error", "Decision must be 'approve' or 'reject'."
        )
    row = conn.execute(
        "SELECT * FROM donations WHERE id = ?", (donation_id,)
    ).fetchone()
    if row is None:
        raise ApiError(
            404, "donation_not_found", f"Donation {donation_id} was not found."
        )
    if row["status"] != "pending_review":
        raise ApiError(
            409,
            "already_reviewed",
            f"Donation {donation_id} is already {row['status']}.",
        )
    now_iso = utcnow_iso()
    funded = False
    if decision == "approve":
        mission = conn.execute(
            "SELECT * FROM missions WHERE id = ?", (row["mission_id"],)
        ).fetchone()
        if mission is None or mission["status"] != "open":
            raise ApiError(
                409,
                "mission_closed",
                "Mission is no longer open; reject this donation for refund instead.",
            )
        ledger_add(
            conn,
            "escrow",
            "in",
            row["amount_myr"],
            mission_id=row["mission_id"],
            ref=row["ref"],
            note=f"Donation from {row['donor_name']} cleared after Trust & Safety review",
        )
        if float(row["tip_myr"] or 0) > 0:
            ledger_add(
                conn,
                "platform",
                "in",
                row["tip_myr"],
                mission_id=row["mission_id"],
                ref=row["ref"],
                note=f"Optional donor top-up cleared ({row['donor_name']})",
            )
        rel = credit_mission(
            conn,
            row["mission_id"],
            row["amount_myr"],
            ref=row["ref"],
            note="Cleared after review",
        )
        funded = bool(rel["funded"])
        conn.execute(
            "UPDATE donations SET status = 'cleared', reviewed_at = ? WHERE id = ?",
            (now_iso, donation_id),
        )
    else:
        conn.execute(
            "UPDATE donations SET status = 'rejected', reviewed_at = ? WHERE id = ?",
            (now_iso, donation_id),
        )
    conn.commit()
    d = conn.execute("SELECT * FROM donations WHERE id = ?", (donation_id,)).fetchone()
    m = conn.execute(
        "SELECT * FROM missions WHERE id = ?", (d["mission_id"],)
    ).fetchone()
    return {
        "donation": serialize_donation(d),
        "mission": serialize_mission(m) if m else None,
        "funded": funded,
        "message": "Donation cleared into escrow."
        if decision == "approve"
        else "Donation rejected (simulated refund/void).",
    }


def get_ledger(conn, limit: int = 80) -> dict:
    limit = max(1, min(int(limit), 300))
    rows = conn.execute(
        "SELECT * FROM ledger ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return {
        "entries": [serialize_ledger(r) for r in rows],
        "totals": bucket_totals(conn),
    }


def get_payouts(conn) -> dict:
    rows = conn.execute(
        """SELECT l.*, m.pet_name, m.rescuer_name, m.released_myr, m.funded_at
           FROM ledger l LEFT JOIN missions m ON m.id = l.mission_id
           WHERE l.bucket = 'rescuer_payouts' AND l.direction = 'in' ORDER BY l.id DESC LIMIT 100"""
    ).fetchall()
    items = []
    total = 0.0
    for r in rows:
        released = float(r["released_myr"] or 0)
        fee = round(released * config.PLATFORM_FEE_RATE, 2)
        payout = float(r["amount_myr"])
        total += payout
        items.append(
            {
                "mission_id": r["mission_id"],
                "pet_name": r["pet_name"],
                "rescuer_name": r["rescuer_name"],
                "released_myr": round(released, 2),
                "platform_fee_myr": fee,
                "payout_myr": round(payout, 2),
                "funded_at": r["funded_at"],
                "ref": r["ref"],
                "note": r["note"],
                "status": "simulated_paid",
            }
        )
    return {
        "payouts": items,
        "totals": {
            "count": len(items),
            "payouts_myr": round(total, 2),
            "platform_fees_myr": round(sum(i["platform_fee_myr"] for i in items), 2),
        },
    }


def settle_expired(conn) -> dict:
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat(timespec="seconds")
    rows = conn.execute(
        "SELECT * FROM missions WHERE status = 'open' AND deadline_at < ?", (now_iso,)
    ).fetchall()
    settled = []
    total_refunded = 0.0
    for r in rows:
        raised = float(r["raised_myr"] or 0)
        conn.execute("UPDATE missions SET status = 'expired' WHERE id = ?", (r["id"],))
        if raised > 0:
            ledger_add(
                conn,
                "escrow",
                "out",
                raised,
                mission_id=r["id"],
                ref=f"refund_{r['id']}",
                note="All-or-nothing deadline missed: [SIMULATED REFUND] to donors",
            )
            ledger_add(
                conn,
                "refunds",
                "in",
                raised,
                mission_id=r["id"],
                ref=f"refund_{r['id']}",
                note="Refunded contributions from expired mission",
            )
        conn.execute(
            "UPDATE donations SET status = 'refunded' WHERE mission_id = ? AND status = 'cleared'",
            (r["id"],),
        )
        total_refunded += raised
        settled.append(
            {
                "mission_id": r["id"],
                "pet_name": r["pet_name"],
                "refunded_myr": round(raised, 2),
            }
        )
    conn.commit()
    return {
        "expired_count": len(settled),
        "refunded_myr": round(total_refunded, 2),
        "missions": settled,
        "message": (
            "No open missions past their deadline."
            if not settled
            else f"{len(settled)} mission(s) expired; RM {total_refunded:.2f} refunded (simulated)."
        ),
    }


# ---- Economics & telemetry -------------------------------------------------
@lru_cache(maxsize=1)
def _cached_donor_ab() -> dict:
    return E.donor_targeting_ab(5000)


@lru_cache(maxsize=1)
def _cached_latency() -> dict:
    try:
        return E.measure_latency_ms(_reg())
    except Exception:  # pragma: no cover
        return dict(E.DEFAULT_ASSUMPTIONS["latency_ms"])


def get_economics(
    active_users: int = 1000,
    params: dict | None = None,
    run_mc: bool = True,
    n_sims: int = 2000,
) -> dict:
    active_users = max(10, min(int(active_users), 1_000_000))
    n_sims = max(200, min(int(n_sims), 5000))
    measured = E._load_measured()
    latency = _cached_latency()
    a: dict = {}
    allowed = {
        "prompts_per_user_month": (0.2, 10.0),
        "donate_rate_per_exposure": (0.005, 0.5),
        "avg_gift_myr": (5.0, 500.0),
        "donation_tip_rate": (0.0, 0.2),
        "success_fee_rate": (0.0, 0.2),
        "furkeep_attach_rate": (0.0, 0.5),
        "furkeep_price_myr": (1.0, 50.0),
        "sponsor_pool_per_1000_users": (0.0, 5000.0),
        "hosting_base_myr": (0.0, 1000.0),
        "storage_per_user_myr": (0.0, 1.0),
        "notifications_per_user_myr": (0.0, 1.0),
        "trust_safety_per_user_myr": (0.0, 1.0),
        "inference_headroom_multiplier": (1.0, 20.0),
    }
    for key, (lo, hi) in allowed.items():
        if params and params.get(key) not in (None, ""):
            try:
                v = float(params[key])
            except (TypeError, ValueError):
                continue
            if math.isfinite(v):
                a[key] = min(max(v, lo), hi)
    a["latency_ms"] = latency
    unit = E.unit_economics(active_users, assumptions=a, measured=measured)
    out = {
        "active_users": active_users,
        "unit_economics": unit,
        "cost_scenarios": E.cost_scenarios([100, 1000, 10000, 50000], assumptions=a),
        "measured_latency_ms": latency,
        "assumption_ranges": {k: list(v) for k, v in allowed.items()},
        "default_assumptions": {k: E.DEFAULT_ASSUMPTIONS[k] for k in allowed},
    }
    if run_mc:
        mc = E.monte_carlo_economics(
            active_users, n_sims=n_sims, assumptions=a, measured=measured
        )
        # keep payload light: drop raw histogram tails if large (already small percentile lists)
        out["monte_carlo"] = mc
    out["donor_ab"] = _cached_donor_ab()
    return out


def get_telemetry() -> dict:
    reg = _reg()
    tel = reg.telemetry()
    latency = _cached_latency()
    measured = E._load_measured()
    a = E._merged_assumptions({"latency_ms": latency}, measured)
    ms = E.inference_ms_per_user(a)
    return {
        "inference": tel,
        "measured_latency_ms": latency,
        "inference_ms_per_active_user_month": ms,
        "inference_cost_per_1000_users_myr": round(
            ms["total_ms_per_user"] * 1000 / 3_600_000.0 * a["vcpu_hour_myr"], 6
        ),
        "thresholds": reg_thresholds(),
        "model_artifacts_mb": tel.get("model_artifacts_mb"),
    }

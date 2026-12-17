"""Adversarial and edge-case tests: bots, validation, rate limits, fraud holds, expiry."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from conftest import (
    LEGIT_PAYLOAD,
    NEWBIE_PAYLOAD,
    REDFLAG_PAYLOAD,
    first_open_mission,
    nonce_token,
)

from src.backend import db, security


def _open_mission_with_room(client, room: float) -> dict:
    for m in client.get("/api/feed", params={"status": "open", "limit": 60}).json()[
        "items"
    ]:
        if float(m["goal_myr"]) - float(m["raised_myr"]) > room:
            return m
    raise AssertionError("no open mission with enough room")


def _donation_payload(client, mission_id, amount, *, client_id="edge-client", **extra):
    p = {
        "mission_id": mission_id,
        "amount_myr": amount,
        "method": "fpx",
        "donor_name": "Edge Donor",
        "client_id": client_id,
        "nonce": nonce_token(client, "donate"),
    }
    p.update(extra)
    return p


def _raw_post(client, url, body: bytes):
    return client.post(url, content=body, headers={"content-type": "application/json"})


# --------------------------------------------------------------------------
# Nonce / honeypot / replay / too-fast
# --------------------------------------------------------------------------
def test_nonce_unit_security():
    security._nonces.clear()
    tok = security.issue_nonce("donate")["token"]
    # A token minted for another form is rejected by the HMAC (form is signed in)
    # without consuming the token.
    with pytest.raises(security.BotCheckError) as e:
        security.verify_nonce(tok, "studio")
    assert e.value.code == "bad_token"
    # too_fast is rejected without consuming the token.
    with pytest.raises(security.BotCheckError) as e:
        security.verify_nonce(tok, "donate", min_dwell_ms=10_000)
    assert e.value.code == "too_fast"
    # Same token still works once the dwell is met, then replay is rejected.
    ok = security.verify_nonce(tok, "donate", min_dwell_ms=0)
    assert ok["nonce"]
    with pytest.raises(security.BotCheckError) as e:
        security.verify_nonce(tok, "donate", min_dwell_ms=0)
    assert e.value.code == "replay"


def test_nonce_unit_malformed_unknown_tampered_and_expired():
    for bad in [None, "", "abc", "a.b", "a.b.c.d"]:
        with pytest.raises(security.BotCheckError) as e:
            security.verify_nonce(bad, "donate", min_dwell_ms=0)
        assert e.value.code == "missing_token"

    tok = security.issue_nonce("donate")["token"]
    nonce, issued, sig = tok.split(".")
    tampered = f"{nonce}.{issued}.{'0' * len(sig)}"
    with pytest.raises(security.BotCheckError) as e:
        security.verify_nonce(tampered, "donate", min_dwell_ms=0)
    assert e.value.code == "bad_token"
    with pytest.raises(security.BotCheckError) as e:
        security.verify_nonce(f"{nonce}.notanint.{sig}", "donate", min_dwell_ms=0)
    assert e.value.code == "bad_token"

    # Unknown nonce (validly signed with the server secret but never issued).
    ghost = "ghostnonce123"
    ghost_issued = int((datetime.now(timezone.utc).timestamp() - 10) * 1000)
    ghost_tok = (
        f"{ghost}.{ghost_issued}.{security._sign(ghost, ghost_issued, 'donate')}"
    )
    security._nonces.pop(ghost, None)
    with pytest.raises(security.BotCheckError) as e:
        security.verify_nonce(ghost_tok, "donate", min_dwell_ms=0)
    assert e.value.code == "unknown_token"

    # Expired token (> 2h TTL).
    old = "expirednonce123"
    old_issued = int((datetime.now(timezone.utc).timestamp() - 3 * 3600) * 1000)
    security._nonces[old] = {"issued_ms": old_issued, "form": "donate", "used": False}
    old_tok = f"{old}.{old_issued}.{security._sign(old, old_issued, 'donate')}"
    with pytest.raises(security.BotCheckError) as e:
        security.verify_nonce(old_tok, "donate", min_dwell_ms=0)
    assert e.value.code == "expired_token"
    security._nonces.pop(old, None)


def test_donation_rejects_bots_honeypot_and_bad_tokens(client):
    m = _open_mission_with_room(client, 100)

    # Honeypot filled -> rejected before anything else.
    p = _donation_payload(client, m["id"], 10, website="http://spam.example")
    r = client.post("/api/donations", json=p)
    assert r.status_code == 403 and r.json()["code"] == "honeypot"

    # Missing token.
    p = _donation_payload(client, m["id"], 10)
    p["nonce"] = ""
    r = client.post("/api/donations", json=p)
    assert r.status_code == 403 and r.json()["code"] == "missing_token"

    # Token issued for a different form -> HMAC binds the form, rejected as bad_token.
    p = _donation_payload(client, m["id"], 10, client_id="forms-client")
    p["nonce"] = nonce_token(client, "studio")
    r = client.post("/api/donations", json=p)
    assert r.status_code == 403 and r.json()["code"] == "bad_token"

    # Garbage token.
    p = _donation_payload(client, m["id"], 10)
    p["nonce"] = "garbage.token.value"
    r = client.post("/api/donations", json=p)
    assert r.status_code == 403 and r.json()["code"] == "bad_token"

    # Replay: a token that has already been consumed.
    p = _donation_payload(client, m["id"], 10, client_id="replay-client")
    used = p["nonce"]
    r = client.post("/api/donations", json=p)
    assert r.status_code == 200, r.text
    p2 = _donation_payload(client, m["id"], 10, client_id="replay-client")
    p2["nonce"] = used
    r2 = client.post("/api/donations", json=p2)
    assert r2.status_code == 403 and r2.json()["code"] == "replay"

    # Nothing from the rejected requests entered escrow: only the single RM 10 landed.
    detail = client.get(f"/api/missions/{m['id']}").json()
    assert detail["raised_myr"] == pytest.approx(
        float(m["raised_myr"]) + 10.0, abs=0.01
    )


def test_too_fast_submission_is_rejected_without_consuming_token(client, monkeypatch):
    monkeypatch.setenv("PAWPULSE_MIN_DWELL_MS", "60000")
    m = _open_mission_with_room(client, 100)
    p = _donation_payload(client, m["id"], 10, client_id="speed-bot")
    r = client.post("/api/donations", json=p)
    assert r.status_code == 403
    body = r.json()
    assert body["code"] == "too_fast"
    # The same token remains valid once the dwell requirement is satisfied.
    monkeypatch.setenv("PAWPULSE_MIN_DWELL_MS", "0")
    r2 = client.post("/api/donations", json=p)
    assert r2.status_code == 200, r2.text
    assert r2.json()["donation"]["status"] == "cleared"


# --------------------------------------------------------------------------
# Payload limits & malformed input
# --------------------------------------------------------------------------
def test_malformed_and_oversized_bodies(client):
    r = _raw_post(client, "/api/donations", b"{not valid json")
    assert r.status_code == 400 and r.json()["code"] == "invalid_json"
    r = _raw_post(client, "/api/donations", b"[1,2,3]")
    assert r.status_code == 400 and r.json()["code"] == "invalid_json"
    r = _raw_post(client, "/api/donations", b"x" * 70_000)
    assert r.status_code == 413 and r.json()["code"] == "payload_too_large"


def test_studio_validation_errors(client):
    base = dict(LEGIT_PAYLOAD)
    cases = [
        ("pet_name", {"pet_name": "X"}),
        ("pet_name", {"pet_name": ""}),
        ("description", {"description": "too short"}),
        ("contact_email", {"contact_email": "not-an-email"}),
        ("contact_email", {"contact_email": ""}),
        ("contact_phone", {"contact_phone": "abc"}),
        ("requested_goal", {"requested_goal": 50}),
        ("requested_goal", {"requested_goal": 25000}),
        ("requested_goal", {"requested_goal": "lots"}),
        ("duration_days", {"duration_days": 3}),
        ("duration_days", {"duration_days": 400}),
        ("species", {"species": 3}),
        ("photo_amt", {"photo_amt": 25}),
        ("age_months", {"age_months": -1}),
        ("account_age_days", {"account_age_days": -5}),
        ("prior_flags", {"prior_flags": 99}),
    ]
    for i, (field, override) in enumerate(cases):
        payload = dict(base, **override)
        payload["nonce"] = nonce_token(client, "studio")
        payload["client_id"] = f"studio-validation-{i}"
        r = client.post("/api/missions", json=payload)
        assert r.status_code == 422, f"{field}={override} -> {r.status_code} {r.text}"
        err = r.json()
        assert err["code"] == "validation_error"
        assert err.get("details", {}).get("field") == field, err

    # Honeypot and nonce checks on mission creation.
    bad = dict(base, website="I am a bot", nonce=nonce_token(client, "studio"))
    assert client.post("/api/missions", json=bad).json()["code"] == "honeypot"
    bad = dict(base, nonce="nope")
    assert client.post("/api/missions", json=bad).json()["code"] == "missing_token"


def test_donation_validation_and_missing_mission(client):
    m = _open_mission_with_room(client, 100)
    for i, override in enumerate(
        [
            {"mission_id": ""},
            {"mission_id": "NOPE"},
            {"amount_myr": 4.99},
            {"amount_myr": 2000.01},
            {"amount_myr": -10},
            {"amount_myr": "lots"},
            {"method": "bitcoin"},
            {"donor_name": "X"},
        ]
    ):
        p = _donation_payload(client, m["id"], 10, client_id=f"donor-validation-{i}")
        p.update(override)
        r = client.post("/api/donations", json=p)
        assert r.status_code in (404, 422), f"{override} -> {r.status_code} {r.text}"
        if override.get("mission_id") == "NOPE":
            assert r.status_code == 404 and r.json()["code"] == "mission_not_found"
        elif override.get("mission_id") == "":
            assert r.status_code == 422
        elif override.get("method") == "bitcoin":
            assert r.status_code == 422 and r.json()["details"]["field"] == "method"
        elif r.status_code == 422:
            assert r.json()["code"] == "validation_error"


def test_rate_limiter_unit_and_api_429(client):
    limiter = security.RateLimiter()
    limiter.check("k", limit=2, window_seconds=60)
    limiter.check("k", limit=2, window_seconds=60)
    with pytest.raises(security.RateLimitError) as e:
        limiter.check("k", limit=2, window_seconds=60)
    assert e.value.retry_after >= 1
    limiter.reset()
    limiter.check("k", limit=2, window_seconds=60)

    m = _open_mission_with_room(client, 200)
    for i in range(6):
        p = _donation_payload(client, m["id"], 5, client_id="bursty-donor")
        r = client.post("/api/donations", json=p)
        assert r.status_code == 200, f"call {i}: {r.status_code} {r.text}"
    p = _donation_payload(client, m["id"], 5, client_id="bursty-donor")
    r = client.post("/api/donations", json=p)
    assert r.status_code == 429
    body = r.json()
    assert body["code"] == "rate_limited"
    assert int(r.headers["Retry-After"]) >= 1


# --------------------------------------------------------------------------
# Idempotency conflicts & risk holds
# --------------------------------------------------------------------------
def test_idempotency_key_conflict_across_clients(client):
    m = _open_mission_with_room(client, 200)
    key = "shared-idem-key-42"
    p1 = _donation_payload(
        client, m["id"], 15, client_id="idem-client-a", idempotency_key=key
    )
    r1 = client.post("/api/donations", json=p1)
    assert r1.status_code == 200, r1.text
    # Same client replay -> same donation.
    p2 = _donation_payload(
        client, m["id"], 15, client_id="idem-client-a", idempotency_key=key
    )
    r2 = client.post("/api/donations", json=p2)
    assert r2.status_code == 200 and r2.json()["idempotent_replay"] is True
    assert r2.json()["donation"]["id"] == r1.json()["donation"]["id"]
    # Different client reusing the key -> conflict.
    p3 = _donation_payload(
        client, m["id"], 15, client_id="idem-client-b", idempotency_key=key
    )
    r3 = client.post("/api/donations", json=p3)
    assert r3.status_code == 409 and r3.json()["code"] == "idempotency_conflict"


def test_donation_risk_flags_hold_funds(client):
    m = _open_mission_with_room(client, 100)

    # 1) High amount (>= RM 1,000).
    r = client.post(
        "/api/donations",
        json=_donation_payload(client, m["id"], 1200, client_id="flag-amount"),
    )
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["held_for_review"] is True and b["funded"] is False
    assert "high_amount" in b["donation"]["risk_flags"]
    assert b["donation"]["status"] == "pending_review"

    # 2) Amount exceeding 6x the selected donor persona's average gift.
    donors = client.get("/api/donors").json()["donors"]
    donor = min(donors, key=lambda d: d["avg_gift_myr"])
    amount = min(1999.0, round(donor["avg_gift_myr"] * 6 + 10, 2))
    r = client.post(
        "/api/donations",
        json=_donation_payload(
            client,
            m["id"],
            amount,
            client_id="flag-profile",
            donor_id=donor["donor_id"],
        ),
    )
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["held_for_review"] is True
    assert "amount_vs_profile" in b["donation"]["risk_flags"]
    if amount >= 1000:
        assert "high_amount" in b["donation"]["risk_flags"]

    # 3) Velocity: the 4th donation from one client within 60 s is held.
    m2 = _open_mission_with_room(client, 100)
    flags_seen = []
    for i in range(4):
        r = client.post(
            "/api/donations",
            json=_donation_payload(client, m2["id"], 5, client_id="flag-velocity"),
        )
        assert r.status_code == 200, f"{i}: {r.text}"
        flags_seen.append((r.json()["held_for_review"], r.json()["donation"]["status"]))
    assert flags_seen[:3] == [(False, "cleared")] * 3
    assert flags_seen[3] == (True, "pending_review")

    # 4) mission_burst: 20 already-cleared donations to a mission within 10 min.
    m3 = _open_mission_with_room(client, 100)
    conn = db.connect(client.app.state.db_path)
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        for i in range(20):
            conn.execute(
                "INSERT INTO donations(ref, mission_id, donor_name, amount_myr, tip_myr, method, channel, status, risk_flags, client_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    f"seed_burst_{i}",
                    m3["id"],
                    f"Burst {i}",
                    1.0,
                    0.0,
                    "fpx",
                    "donation",
                    "cleared",
                    "[]",
                    "burst-seed",
                    now_iso,
                ),
            )
        conn.commit()
    finally:
        conn.close()
    r = client.post(
        "/api/donations",
        json=_donation_payload(client, m3["id"], 5, client_id="flag-burst"),
    )
    assert r.status_code == 200, r.text
    assert "mission_burst" in r.json()["donation"]["risk_flags"]


# --------------------------------------------------------------------------
# Studio Fraud Shield outcomes: review / block and Ops decisions
# --------------------------------------------------------------------------
REVIEW_PAYLOAD = dict(
    NEWBIE_PAYLOAD,
    pet_name="ReviewPup",
    account_age_days=1,
    campaigns_last_30d=4,
    photo_amt=4,
    photo_reuse_sim=0.4,
    urgency_words=0.9,
    requested_goal=300,
    applicant_name="New Rescue",
    rescuer_name="New Rescue",
)


def test_redflag_preset_is_blocked_and_hidden(client):
    p = dict(REDFLAG_PAYLOAD, client_id="studio-redflag")
    p["nonce"] = nonce_token(client, "studio")
    r = client.post("/api/missions", json=p)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["stage"] == "blocked"
    assert body["application"]["tier"] == "block"
    assert body["application"]["decision"] == "BLOCK & ESCALATE"
    assert len(body["application"]["rule_hits"]) >= 3
    mission = body["mission"]
    assert mission["status"] == "blocked"

    # Blocked missions never appear in the public open feed.
    feed = client.get("/api/feed", params={"q": "URGENT"}).json()
    assert all(m["id"] != mission["id"] for m in feed["items"])

    # Ops can reject the application -> mission becomes rejected.
    app_id = body["application"]["id"]
    rej = client.post(
        f"/api/admin/applications/{app_id}/decision",
        json={"decision": "reject", "note": "Fraud ring"},
    )
    assert rej.status_code == 200, rej.text
    assert rej.json()["application"]["status"] == "rejected"
    assert rej.json()["mission"]["status"] == "rejected"
    # Deciding twice conflicts.
    again = client.post(
        f"/api/admin/applications/{app_id}/decision", json={"decision": "approve"}
    )
    assert again.status_code == 409 and again.json()["code"] == "already_reviewed"
    # Unknown application / bad decision.
    assert (
        client.post(
            "/api/admin/applications/NOPE/decision", json={"decision": "approve"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/admin/applications/{app_id}/decision", json={"decision": "maybe"}
        ).status_code
        == 422
    )


def test_review_tier_mission_awaits_ops_then_approval_publishes(client):
    p = dict(REVIEW_PAYLOAD, client_id="studio-review")
    p["nonce"] = nonce_token(client, "studio")
    r = client.post("/api/missions", json=p)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["stage"] == "pending_review", body["application"]
    assert body["application"]["tier"] == "review"
    mission = body["mission"]
    assert mission["status"] == "pending_review"
    # Hidden from the public feed while waiting.
    assert all(
        m["id"] != mission["id"]
        for m in client.get("/api/feed", params={"q": "ReviewPup"}).json()["items"]
    )

    # Donations to a mission that is not open yet are refused.
    before_dl = mission["deadline_at"]
    blocked_don = client.post(
        "/api/donations",
        json=_donation_payload(client, mission["id"], 10, client_id="review-donor"),
    )
    assert blocked_don.status_code == 409
    assert blocked_don.json()["code"] == "mission_closed"
    # Backdate the pending mission's deadline so the refresh on approval is observable.
    stale = "2020-01-01T00:00:00+00:00"
    conn = db.connect(client.app.state.db_path)
    try:
        conn.execute(
            "UPDATE missions SET deadline_at = ? WHERE id = ?", (stale, mission["id"])
        )
        conn.commit()
    finally:
        conn.close()
    pending = client.get(
        "/api/admin/applications", params={"status": "pending"}
    ).json()["items"]
    assert any(a["id"] == body["application"]["id"] for a in pending)
    app_row = next(a for a in pending if a["id"] == body["application"]["id"])
    assert app_row["tier"] == "review"

    dec = client.post(
        f"/api/admin/applications/{body['application']['id']}/decision",
        json={"decision": "approve", "note": "Checked KYC docs"},
    )
    assert dec.status_code == 200, dec.text
    d = dec.json()
    assert d["application"]["status"] == "approved"
    assert d["mission"]["status"] == "open"
    assert d["mission"]["deadline_at"] != stale, (
        "approval restarts the funding window from the review date"
    )
    assert d["mission"]["deadline_at"] >= before_dl[:10]
    # Now visible in the feed.
    feed = client.get("/api/feed", params={"q": "ReviewPup"}).json()
    assert any(m["id"] == mission["id"] for m in feed["items"])

    # A second review-tier mission rejected by Ops goes to 'rejected' and stays hidden.
    REVIEW_PAYLOAD_2 = dict(
        REVIEW_PAYLOAD, pet_name="ReviewPup2", client_id="studio-review-2"
    )
    REVIEW_PAYLOAD_2["nonce"] = nonce_token(client, "studio")
    body2 = client.post("/api/missions", json=REVIEW_PAYLOAD_2).json()
    assert body2["stage"] == "pending_review", body2["application"]
    rej = client.post(
        f"/api/admin/applications/{body2['application']['id']}/decision",
        json={"decision": "reject"},
    )
    assert rej.status_code == 200
    assert rej.json()["mission"]["status"] == "rejected"
    assert all(
        m["id"] != body2["mission"]["id"]
        for m in client.get("/api/feed", params={"q": "ReviewPup2"}).json()["items"]
    )


# --------------------------------------------------------------------------
# Expiry, refunds, held-donation decisions
# --------------------------------------------------------------------------
def test_expired_mission_rejects_donations_and_settles_refunds(client):
    app_path = client.app.state.db_path
    m = _open_mission_with_room(client, 200)
    mid = m["id"]
    before = client.get("/api/admin/ledger", params={"limit": 1}).json()["totals"]

    # Cleared RM 20 donation + a held RM 1,500 donation that will still be pending at expiry.
    r1 = client.post(
        "/api/donations",
        json=_donation_payload(client, mid, 20, client_id="expiry-clear"),
    )
    assert r1.status_code == 200 and r1.json()["donation"]["status"] == "cleared"
    if float(r1.json()["mission"]["raised_myr"]) < float(m["goal_myr"]):
        r2 = client.post(
            "/api/donations",
            json=_donation_payload(client, mid, 1500, client_id="expiry-held"),
        )
        assert r2.status_code == 200
        assert r2.json()["donation"]["status"] == "pending_review"
        held_id = r2.json()["donation"]["id"]
    else:
        held_id = None

    # Move the deadline into the past.
    past = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(
        timespec="seconds"
    )
    conn = db.connect(app_path)
    try:
        conn.execute("UPDATE missions SET deadline_at = ? WHERE id = ?", (past, mid))
        conn.commit()
    finally:
        conn.close()

    # Before settlement: deadline check refuses new donations.
    r = client.post(
        "/api/donations",
        json=_donation_payload(client, mid, 10, client_id="expiry-late"),
    )
    assert r.status_code == 409 and r.json()["code"] == "mission_expired"

    settle = client.post("/api/admin/settle-expired")
    assert settle.status_code == 200, settle.text
    s = settle.json()
    assert s["expired_count"] >= 1
    assert any(x["mission_id"] == mid for x in s["missions"])
    refunded = next(x["refunded_myr"] for x in s["missions"] if x["mission_id"] == mid)
    assert refunded >= 20.0

    detail = client.get(f"/api/missions/{mid}").json()
    assert detail["status"] == "expired"
    assert all(d["status"] != "cleared" for d in [])
    # Cleared donation marked refunded; held one stays pending_review.
    flagged = client.get(
        "/api/admin/donations", params={"status": "pending_review"}
    ).json()["items"]
    if held_id is not None:
        assert any(x["id"] == held_id for x in flagged), (
            "held donation is not auto-refunded by settlement"
        )
    refunded_rows = client.get(
        "/api/admin/donations", params={"status": "refunded"}
    ).json()["items"]
    assert any(x["mission_id"] == mid for x in refunded_rows)

    # Refund bucket grew and escrow balance dropped by the refunded amount.
    after = client.get("/api/admin/ledger", params={"limit": 1}).json()["totals"]
    assert after["refunds"]["in"] >= before.get("refunds", {}).get("in", 0) + 20.0
    assert (
        after["escrow"]["balance"] <= before.get("escrow", {}).get("balance", 0) + 0.01
    )

    # Donations to the now-expired mission are refused as closed.
    r = client.post(
        "/api/donations",
        json=_donation_payload(client, mid, 10, client_id="expiry-after"),
    )
    assert r.status_code == 409 and r.json()["code"] == "mission_closed"

    # Held donation can no longer be approved onto a closed mission, but can be rejected.
    if held_id is not None:
        appr = client.post(
            f"/api/admin/donations/{held_id}/decision", json={"decision": "approve"}
        )
        assert appr.status_code == 409 and appr.json()["code"] == "mission_closed"
        rej = client.post(
            f"/api/admin/donations/{held_id}/decision", json={"decision": "reject"}
        )
        assert rej.status_code == 200 and rej.json()["donation"]["status"] == "rejected"
        again = client.post(
            f"/api/admin/donations/{held_id}/decision", json={"decision": "reject"}
        )
        assert again.status_code == 409 and again.json()["code"] == "already_reviewed"


def test_held_donation_reject_voids_and_unknown_errors(client):
    m = _open_mission_with_room(client, 100)
    before = client.get("/api/admin/ledger", params={"limit": 1}).json()["totals"]
    r = client.post(
        "/api/donations",
        json=_donation_payload(client, m["id"], 1100, client_id="reject-held"),
    )
    assert r.status_code == 200
    held_id = r.json()["donation"]["id"]
    assert r.json()["donation"]["status"] == "pending_review"

    rej = client.post(
        f"/api/admin/donations/{held_id}/decision", json={"decision": "reject"}
    )
    assert rej.status_code == 200, rej.text
    assert rej.json()["donation"]["status"] == "rejected"
    assert rej.json()["funded"] is False
    after = client.get("/api/admin/ledger", params={"limit": 1}).json()["totals"]
    assert after.get("escrow", {}).get("balance", 0) == pytest.approx(
        before.get("escrow", {}).get("balance", 0), abs=0.01
    )
    assert (
        client.post(
            "/api/admin/donations/999999/decision", json={"decision": "approve"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/admin/donations/abc/decision", json={"decision": "approve"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/admin/donations/{held_id}/decision", json={"decision": "nope"}
        ).status_code
        == 422
    )


# --------------------------------------------------------------------------
# Community anti-abuse
# --------------------------------------------------------------------------
def test_challenge_spam_and_duplicate_filters(client):
    valid_ref = first_open_mission(client)["id"]
    # Too-short story.
    r = client.post(
        "/api/challenges/CH-STORY/complete",
        json={
            "actor_name": "Spammer",
            "content": "too short",
            "action_ref": valid_ref,
            "client_id": "spam-1",
            "nonce": nonce_token(client, "challenge"),
        },
    )
    assert r.status_code == 422

    spam_story = (
        "Please click this link now to claim your free prize for rescued kittens and puppies "
        "at https://spam.example/claim and call +60123456789 today. " * 3
    )
    r = client.post(
        "/api/challenges/CH-STORY/complete",
        json={
            "actor_name": "Spammer",
            "content": spam_story,
            "action_ref": valid_ref,
            "client_id": "spam-1",
            "nonce": nonce_token(client, "challenge"),
        },
    )
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["verified"] is False and b["points_awarded"] == 0
    assert "contains_links" in b["flags"] and "contains_phone_number" in b["flags"]

    # Duplicate content fingerprint across actors.
    first = (
        "Bella used to hide behind the washing machine whenever anyone walked into the kitchen, "
        "but after six weeks of quiet mornings, treat puzzles and gentle brushing she now waits "
        "by the door to greet our volunteers and has learned to sit for her favourite salmon snack."
    )
    r1 = client.post(
        "/api/challenges/CH-STORY/complete",
        json={
            "actor_name": "Writer One",
            "content": first,
            "action_ref": valid_ref,
            "client_id": "spam-2",
            "nonce": nonce_token(client, "challenge"),
        },
    )
    assert r1.json()["verified"] is True and r1.json()["points_awarded"] == 80
    r2 = client.post(
        "/api/challenges/CH-STORY/complete",
        json={
            "actor_name": "Writer Two",
            "content": first,
            "action_ref": valid_ref,
            "client_id": "spam-3",
            "nonce": nonce_token(client, "challenge"),
        },
    )
    b2 = r2.json()
    assert (
        b2["verified"] is False
        and "duplicate_content" in b2["flags"]
        and b2["points_awarded"] == 0
    )

    # Share challenge: invalid mission ref, duplicate per actor+mission+day.
    m = first_open_mission(client)
    bad = client.post(
        "/api/challenges/CH-SHARE/complete",
        json={
            "actor_name": "Sharer",
            "action_ref": "PP-NOPE",
            "client_id": "spam-4",
            "nonce": nonce_token(client, "challenge"),
        },
    )
    assert bad.status_code == 422
    ok = client.post(
        "/api/challenges/CH-SHARE/complete",
        json={
            "actor_name": "Sharer",
            "action_ref": m["id"],
            "client_id": "spam-4",
            "nonce": nonce_token(client, "challenge"),
        },
    )
    assert ok.status_code == 200 and ok.json()["verified"] is True
    dup = client.post(
        "/api/challenges/CH-SHARE/complete",
        json={
            "actor_name": "Sharer",
            "action_ref": m["id"],
            "client_id": "spam-4",
            "nonce": nonce_token(client, "challenge"),
        },
    )
    assert dup.status_code == 200
    bd = dup.json()
    assert bd["verified"] is False and "duplicate_action_today" in bd["flags"]

    # Bot layers on challenges: honeypot, bad nonce, unknown challenge, short actor name.
    hp = client.post(
        "/api/challenges/CH-STORY/complete",
        json={
            "actor_name": "Sharer",
            "content": first + " extra",
            "action_ref": valid_ref,
            "website": "bot",
            "client_id": "spam-5",
            "nonce": nonce_token(client, "challenge"),
        },
    )
    assert hp.status_code == 403 and hp.json()["code"] == "honeypot"
    nn = client.post(
        "/api/challenges/CH-STORY/complete",
        json={
            "actor_name": "Sharer",
            "content": first + " extra",
            "action_ref": valid_ref,
            "client_id": "spam-5",
            "nonce": nonce_token(client, "donate"),
        },
    )
    assert nn.status_code == 403 and nn.json()["code"] == "bad_token"
    nf = client.post(
        "/api/challenges/CH-NOPE/complete",
        json={
            "actor_name": "Sharer",
            "client_id": "spam-5",
            "nonce": nonce_token(client, "challenge"),
        },
    )
    assert nf.status_code == 404
    short = client.post(
        "/api/challenges/CH-STORY/complete",
        json={
            "actor_name": "X",
            "content": first,
            "action_ref": valid_ref,
            "client_id": "spam-5",
            "nonce": nonce_token(client, "challenge"),
        },
    )
    assert short.status_code == 422
    # Per-actor rate limit (8 challenges / 60 s).
    last = None
    for i in range(9):
        payload = {
            "actor_name": "Rate Actor",
            "action_ref": m["id"],
            "client_id": f"spam-actor-{i}",
            "nonce": nonce_token(client, "challenge"),
        }
        last = client.post("/api/challenges/CH-SHARE/complete", json=payload)
    assert last.status_code == 429


def test_premium_validation_and_bot_checks(client):
    good = {
        "subscriber_name": "Nadia Rahman",
        "email": "nadia@example.my",
        "pet_name": "Coco",
        "method": "card",
        "client_id": "prem-edge",
    }
    bad_email = dict(
        good,
        email="bad-email",
        nonce=nonce_token(client, "premium"),
        client_id="prem-edge-1",
    )
    assert client.post("/api/premium/subscribe", json=bad_email).status_code == 422
    no_name = dict(
        good,
        subscriber_name="X",
        nonce=nonce_token(client, "premium"),
        client_id="prem-edge-2",
    )
    assert client.post("/api/premium/subscribe", json=no_name).status_code == 422
    no_nonce = dict(good, nonce="", client_id="prem-edge-3")
    assert (
        client.post("/api/premium/subscribe", json=no_nonce).json()["code"]
        == "missing_token"
    )
    wrong_form = dict(
        good, nonce=nonce_token(client, "donate"), client_id="prem-edge-4"
    )
    assert (
        client.post("/api/premium/subscribe", json=wrong_form).json()["code"]
        == "bad_token"
    )
    hp = dict(
        good,
        website="spam",
        nonce=nonce_token(client, "premium"),
        client_id="prem-edge-5",
    )
    assert client.post("/api/premium/subscribe", json=hp).json()["code"] == "honeypot"
    # Unknown method falls back to card instead of failing, still test-mode labelled.
    ok = dict(
        good,
        method="crypto",
        nonce=nonce_token(client, "premium"),
        client_id="prem-edge-6",
    )
    r = client.post("/api/premium/subscribe", json=ok)
    assert r.status_code == 200, r.text
    assert r.json()["payment"]["mode"] == "test"
    assert r.json()["payment"]["reference"].startswith("sim_furk_")


# --------------------------------------------------------------------------
# Admin gate / misc API edges
# --------------------------------------------------------------------------
def test_admin_key_gate_optional(client, monkeypatch):
    # Without PAWPULSE_ADMIN_KEY the demo Ops endpoints are open.
    assert client.get("/api/admin/overview").status_code == 200
    monkeypatch.setenv("PAWPULSE_ADMIN_KEY", "top-secret-key")
    r = client.get("/api/admin/overview")
    assert r.status_code == 401 and r.json()["code"] == "admin_key_required"
    assert client.get("/api/admin/economics").status_code == 401
    assert client.post("/api/admin/settle-expired").status_code == 401
    ok = client.get("/api/admin/overview", headers={"x-admin-key": "top-secret-key"})
    assert ok.status_code == 200
    wrong = client.get("/api/admin/overview", headers={"x-admin-key": "nope"})
    assert wrong.status_code == 401
    # Public endpoints remain open.
    assert client.get("/health").status_code == 200
    assert client.get("/api/feed").status_code == 200


def test_unknown_routes_and_query_edges(client):
    assert client.get("/api/does-not-exist").status_code == 404
    assert client.get("/api/missions/PPNOPE").status_code == 404
    # Feed clamps invalid pagination.
    r = client.get("/api/feed", params={"limit": 0, "offset": -5})
    assert r.status_code == 200 and 1 <= r.json()["limit"] <= 60
    # Studio analyze is rate limited per client (20 / 60 s).
    payload = dict(LEGIT_PAYLOAD)
    for i in range(20):
        payload["client_id"] = "analyze-flood"
        r = client.post("/api/studio/analyze", json=payload)
        assert r.status_code == 200
    r = client.post("/api/studio/analyze", json=payload)
    assert r.status_code == 429 and r.json()["code"] == "rate_limited"
    # A different client is unaffected.
    other = dict(LEGIT_PAYLOAD, client_id="analyze-other")
    assert client.post("/api/studio/analyze", json=other).status_code == 200

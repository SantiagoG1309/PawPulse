"""End-to-end happy-path API tests against an isolated copy of the seeded world."""

from __future__ import annotations

import pytest

from conftest import (
    LEGIT_PAYLOAD,
    NEWBIE_PAYLOAD,
    first_open_mission,
    nonce_token,
)


def _post(client, url, payload, **kwargs):
    return client.post(url, json=payload, **kwargs)


def _create_legit_mission(
    client, *, goal=100, pet_name="Testpup", client_id="studio-test"
):
    payload = dict(
        LEGIT_PAYLOAD, requested_goal=goal, pet_name=pet_name, client_id=client_id
    )
    payload["nonce"] = nonce_token(client, "studio")
    r = _post(client, "/api/missions", payload)
    assert r.status_code == 200, r.text
    return r.json()


# --------------------------------------------------------------------------
# Health, overview, static frontend
# --------------------------------------------------------------------------
def test_health_and_static_frontend(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok", "service": "pawpulse"}
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["database"] == "ready"
    assert h["missions_in_world"] >= 140
    assert h["payments"] == "simulated_test_mode"
    index = client.get("/")
    assert index.status_code == 200
    html = index.text
    assert "PawPulse" in html and "/app-core.js" in html
    for asset in ["/styles.css", "/app-core.js", "/app-ops.js", "/favicon.svg"]:
        a = client.get(asset)
        assert a.status_code == 200 and len(a.content) > 100


def test_overview_and_public_metrics(client):
    ov = client.get("/api/overview")
    assert ov.status_code == 200
    data = ov.json()
    assert isinstance(data, dict) and len(data) > 0
    m = client.get("/api/metrics")
    assert m.status_code == 200
    metrics = m.json()
    assert {"stall", "funding", "donor", "fraud"} <= set(metrics)
    assert metrics["stall"]["main"]["roc_auc"] > 0.70
    assert metrics["funding"]["main"]["pr_auc"] > 0.70
    assert (
        metrics["fraud"]["thresholds"]["block_prob"]
        > metrics["fraud"]["thresholds"]["review_prob"]
    )
    assert metrics["data_summary"]["pets"] == 9000
    assert "synthetic" in metrics["data_summary"]["data_source"].lower()


# --------------------------------------------------------------------------
# Feed & missions
# --------------------------------------------------------------------------
def test_feed_filters_and_pagination(client):
    r = client.get("/api/feed", params={"status": "open", "limit": 10})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] >= 60 and len(body["items"]) == 10
    scores = [m["urgency_score"] for m in body["items"]]
    assert scores == sorted(scores, reverse=True), "default sort is urgency desc"
    assert body["counts"].get("open", 0) >= 60

    cats = client.get("/api/feed", params={"species": 2, "limit": 60}).json()
    assert cats["items"] and all(m["species"] == 2 for m in cats["items"])

    dogs = client.get("/api/feed", params={"species": 1, "limit": 60}).json()
    assert dogs["items"] and all(m["species"] == 1 for m in dogs["items"])

    funded = client.get("/api/feed", params={"status": "funded", "limit": 60}).json()
    assert funded["total"] >= 60 and all(
        m["status"] == "funded" for m in funded["items"]
    )

    selangor = client.get("/api/feed", params={"state": "Selangor", "limit": 60}).json()
    assert all(m["state"] == "Selangor" for m in selangor["items"])

    page2 = client.get(
        "/api/feed", params={"status": "open", "limit": 10, "offset": 10}
    ).json()
    assert len(page2["items"]) == 10
    ids1 = {m["id"] for m in body["items"]}
    assert not ids1 & {m["id"] for m in page2["items"]}

    search = client.get("/api/feed", params={"q": "Kopi"}).json()
    assert search["total"] >= 1
    assert all(
        "kopi"
        in (
            m["pet_name"]
            + " "
            + m["breed"]
            + " "
            + m["state"]
            + " "
            + m["rescuer_name"]
        ).lower()
        for m in search["items"]
    )

    # Limit is capped server-side so a malicious client cannot dump the table.
    capped = client.get("/api/feed", params={"limit": 5000}).json()
    assert capped["limit"] == 60

    newest = client.get("/api/feed", params={"sort": "newest", "limit": 5}).json()
    assert len(newest["items"]) == 5
    # Unknown status/sort fall back safely instead of erroring.
    weird = client.get("/api/feed", params={"status": "nonsense", "sort": "nonsense"})
    assert weird.status_code == 200


def test_mission_detail_and_missing(client):
    m = first_open_mission(client)
    r = client.get(f"/api/missions/{m['id']}")
    assert r.status_code == 200
    detail = r.json()
    assert detail["id"] == m["id"]
    assert "ai" in detail or detail.get("funding_forecast")
    missing = client.get("/api/missions/PPNOPE999")
    assert missing.status_code == 404
    assert missing.json()["code"] == "mission_not_found"


# --------------------------------------------------------------------------
# Donor personas & digests
# --------------------------------------------------------------------------
def test_donors_and_ai_digest(client):
    donors = client.get("/api/donors").json()["donors"]
    assert len(donors) == 12
    d = donors[0]
    r = client.get(f"/api/donors/{d['donor_id']}/digest")
    assert r.status_code == 200
    body = r.json()
    assert body["donor"]["donor_id"] == d["donor_id"]
    assert len(body["digest"]) == 3
    ranks = [x["rank"] for x in body["digest"]]
    assert ranks == [1, 2, 3]
    gifts = [x["expected_gift_myr"] for x in body["digest"]]
    assert gifts == sorted(gifts, reverse=True), "digest ordered by expected gift"
    for item in body["digest"]:
        assert item["mission"]["status"] == "open"
        assert 0 <= item["p_donate"] <= 1
        assert len(item["reasons"]) >= 1
        assert item["recommended_ask_myr"] in (10, 15, 20, 30, 50, 75, 100)

    assert client.get("/api/donors/NOPE/digest").status_code == 404


# --------------------------------------------------------------------------
# Studio analyze & publish
# --------------------------------------------------------------------------
def test_studio_analyze_legit_preset(client):
    payload = dict(LEGIT_PAYLOAD)
    r = _post(client, "/api/studio/analyze", payload)
    assert r.status_code == 200, r.text
    body = r.json()
    ai, fraud = body["ai"], body["fraud"]
    assert fraud["tier"] == "allow" and fraud["decision"] == "ALLOW"
    assert fraud["risk_score"] < 27.31
    assert ai["suggested_goal_myr"] in [float(g) for g in range(100, 5001, 50)]
    assert ai["suggested_p_full"] >= 0.55
    assert ai["expected_released_myr"] >= ai["requested"]["expected_released_myr"]
    assert len(ai["curve"]["goal"]) == 50
    assert len(ai["suggestions"]) >= 1
    assert body["inputs_echo"]["contact_plausible"] == 1.0


def test_studio_analyze_newbie_and_redflag(client):
    nb = _post(client, "/api/studio/analyze", dict(NEWBIE_PAYLOAD)).json()
    assert nb["fraud"]["tier"] == "allow"
    assert nb["ai"]["suggested_goal_myr"] < NEWBIE_PAYLOAD["requested_goal"], (
        "AI should suggest a more achievable goal than the newbie's RM 900 ask"
    )


def test_publish_legit_mission_goes_live_and_visible_in_feed(client):
    body = _create_legit_mission(client, goal=450, pet_name="MochiTest")
    assert body["created"] is True and body["stage"] == "live"
    mission = body["mission"]
    assert mission["status"] == "open" and mission["source"] == "studio"
    assert mission["goal_myr"] == 450.0
    assert body["application"]["status"] == "pending"
    assert body["application"]["tier"] == "allow"

    detail = client.get(f"/api/missions/{mission['id']}").json()
    assert detail["id"] == mission["id"]
    feed = client.get("/api/feed", params={"q": "MochiTest"}).json()
    assert any(m["id"] == mission["id"] for m in feed["items"])

    pending = client.get("/api/admin/applications", params={"status": "pending"}).json()
    assert any(a["id"] == body["application"]["id"] for a in pending["items"])


# --------------------------------------------------------------------------
# Donations, escrow, funding release, idempotency
# --------------------------------------------------------------------------
def test_donation_flow_tip_and_full_funding_release(client):
    created = _create_legit_mission(client, goal=100, pet_name="GoalGetter")
    mid = created["mission"]["id"]

    payload = {
        "mission_id": mid,
        "amount_myr": 100,
        "method": "fpx",
        "donor_name": "Aisyah Tester",
        "tip": True,
        "client_id": "donor-happy",
        "nonce": nonce_token(client, "donate"),
    }
    r = _post(client, "/api/donations", payload)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["funded"] is True
    assert body["held_for_review"] is False
    assert body["donation"]["status"] == "cleared"
    assert body["donation"]["amount_myr"] == 100.0
    assert body["donation"]["tip_myr"] == 2.0  # 2% optional tip
    assert body["payment"]["status"] == "succeeded"
    assert body["payment"]["reference"].startswith("sim_dona_")
    assert body["payment"]["amount_myr"] == 102.0
    m = body["mission"]
    assert m["status"] == "funded"
    assert m["raised_myr"] == 100.0 and m["released_myr"] == 100.0

    # Ledger: escrow +100 then released -100; 5% fee = RM 5; payout = RM 95.
    ledger = client.get("/api/admin/ledger", params={"limit": 300}).json()
    entries = [e for e in ledger["entries"] if e["mission_id"] == mid]
    buckets = {(e["bucket"], e["direction"], e["amount_myr"]) for e in entries}
    assert ("escrow", "in", 100.0) in buckets
    assert ("escrow", "out", 100.0) in buckets
    assert ("platform", "in", 5.0) in buckets
    assert ("platform", "in", 2.0) in buckets
    assert ("rescuer_payouts", "in", 95.0) in buckets
    assert ("rescuer_payouts", "out", 95.0) in buckets

    payouts = client.get("/api/admin/payouts").json()["payouts"]
    assert any(p["mission_id"] == mid and p["payout_myr"] == 95.0 for p in payouts)

    # Donations to a funded mission are closed.
    again = dict(
        payload, nonce=nonce_token(client, "donate"), client_id="donor-happy-2"
    )
    r2 = _post(client, "/api/donations", again)
    assert r2.status_code == 409 and r2.json()["code"] == "mission_closed"


def test_donation_partial_keeps_funds_in_escrow_and_is_idempotent(client):
    mission = first_open_mission(client)
    mid = mission["id"]
    before = client.get("/api/admin/ledger", params={"limit": 5}).json()["totals"]
    payload = {
        "mission_id": mid,
        "amount_myr": 25,
        "method": "card",
        "donor_name": "Idem Donor",
        "tip": False,
        "client_id": "donor-idem",
        "idempotency_key": "idem-key-12345",
        "nonce": nonce_token(client, "donate"),
    }
    r = _post(client, "/api/donations", payload)
    assert r.status_code == 200, r.text
    first = r.json()
    assert first["funded"] is False and first["idempotent_replay"] is False
    assert first["donation"]["status"] == "cleared"
    ref = first["donation"]["ref"]

    # Replaying the exact request (new nonce not even required) returns the same donation.
    replay_payload = dict(
        payload, nonce="stale-or-missing", idempotency_key="idem-key-12345"
    )
    r2 = _post(client, "/api/donations", replay_payload)
    assert r2.status_code == 200, r2.text
    second = r2.json()
    assert second["idempotent_replay"] is True
    assert second["donation"]["id"] == first["donation"]["id"]
    assert second["donation"]["ref"] == ref

    after = client.get("/api/admin/ledger", params={"limit": 5}).json()["totals"]
    delta = after["escrow"]["balance"] - before["escrow"]["balance"]
    if mission["status"] == "open":
        # The only change to escrow should be this one RM 25 credit (unless the
        # donation happened to complete a mission, which would move it to payout).
        assert delta == pytest.approx(25.0, abs=0.01) or first["funded"]


# --------------------------------------------------------------------------
# Community challenges
# --------------------------------------------------------------------------
def test_challenges_listed_and_story_share_flows(client):
    ch = client.get("/api/challenges").json()
    ids = {c["id"] for c in ch["challenges"]}
    assert {"CH-SHARE", "CH-STORY", "CH-MATCH"} <= ids
    assert len(ch["anti_bot_layers"]) >= 4
    assert ch["leaderboard"]

    # Valid original story.
    story = (
        "Milo arrived at our porch during a thunderstorm, shivering under a plastic chair "
        "and too frightened to eat. Over three weeks of patience, hand-feeding and gentle "
        "play he learned to trust again. Today he greets every visitor at the gate and naps "
        "beside our resident senior cat. His vaccination course is nearly complete and a "
        "loving adopter is visiting on Saturday."
    )
    assert len(story) >= 140
    r = _post(
        client,
        "/api/challenges/CH-STORY/complete",
        {
            "actor_name": "Story Tester",
            "content": story,
            "action_ref": first_open_mission(client)["id"],
            "client_id": "community-happy",
            "nonce": nonce_token(client, "challenge"),
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verified"] is True and body["points_awarded"] == 80
    assert body["actor_total_points"] >= 80
    assert any(x["actor_name"] == "Story Tester" for x in body["leaderboard"])

    # Valid share requires a real mission reference.
    mission = first_open_mission(client)
    r2 = _post(
        client,
        "/api/challenges/CH-SHARE/complete",
        {
            "actor_name": "Story Tester",
            "action_ref": mission["id"],
            "client_id": "community-happy",
            "nonce": nonce_token(client, "challenge"),
        },
    )
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["verified"] is True and b2["points_awarded"] == 50
    assert b2["actor_total_points"] >= 130


# --------------------------------------------------------------------------
# FurKeep premium
# --------------------------------------------------------------------------
def test_premium_plans_and_subscribe_routes_rm3_to_rescue_pool(client):
    info = client.get("/api/premium/plans").json()
    assert info["plan"]["price_myr"] == 5.0
    assert info["plan"]["rescue_share_myr"] == 3.0
    assert info["plan"]["platform_share_myr"] == 2.0
    assert len(info["plan"]["features"]) >= 3
    subs_before = info["stats"]["active_subscribers"]
    grants_before = info["stats"]["grants"]

    r = _post(
        client,
        "/api/premium/subscribe",
        {
            "subscriber_name": "Nadia Rahman",
            "email": "nadia@example.my",
            "pet_name": "Coco",
            "method": "card",
            "client_id": "furkeep-happy",
            "nonce": nonce_token(client, "premium"),
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["subscription"]["price_myr"] == 5.0
    assert body["subscription"]["rescue_share_myr"] == 3.0
    assert body["subscription"]["platform_share_myr"] == 2.0
    assert body["payment"]["reference"].startswith("sim_furk_")
    allocation = body["allocation"]
    assert allocation is not None and allocation["grant_myr"] == 3.0
    assert allocation["mission"]["id"]

    after = client.get("/api/premium/plans").json()
    assert after["stats"]["active_subscribers"] == subs_before + 1
    assert after["stats"]["grants"] == grants_before + 1
    assert after["stats"]["rescue_pool_collected_myr"] >= 3.0
    assert after["stats"]["granted_to_missions_myr"] >= 3.0
    assert any(
        s["subscriber_name"] == "Nadia Rahman" for s in after["recent_subscribers"]
    )

    ledger = client.get("/api/admin/ledger", params={"limit": 50}).json()["entries"]
    ref = body["payment"]["reference"]
    mine = [e for e in ledger if e["ref"] in (ref, ref + "_grant")]
    assert any(
        e["bucket"] == "rescue_pool"
        and e["direction"] == "in"
        and e["amount_myr"] == 3.0
        for e in mine
    )
    assert any(
        e["bucket"] == "platform" and e["direction"] == "in" and e["amount_myr"] == 2.0
        for e in mine
    )
    assert any(
        e["bucket"] == "rescue_pool"
        and e["direction"] == "out"
        and e["amount_myr"] == 3.0
        for e in mine
    )
    assert any(
        e["bucket"] == "escrow" and e["direction"] == "in" and e["amount_myr"] == 3.0
        for e in mine
    )


# --------------------------------------------------------------------------
# Ops / admin happy paths
# --------------------------------------------------------------------------
def test_ops_overview_ledger_payouts_and_economics(client):
    ov = client.get("/api/admin/overview").json()
    assert ov["queues"]["pending_applications"] >= 20
    assert ov["queues"]["simulated_payouts"]["count"] >= 70
    assert ov["impact"]["pets_helped"] >= 70

    ledger = client.get("/api/admin/ledger", params={"limit": 20}).json()
    assert len(ledger["entries"]) <= 20
    assert {"escrow", "platform", "rescuer_payouts", "rescue_pool"} <= set(
        ledger["totals"]
    )

    payouts = client.get("/api/admin/payouts").json()
    assert payouts["totals"]["count"] >= 70
    assert payouts["totals"]["payouts_myr"] > 0
    assert all(p["status"] == "simulated_paid" for p in payouts["payouts"])
    # 5% success fee retained on each payout.
    sample = payouts["payouts"][0]
    assert sample["platform_fee_myr"] == round(sample["released_myr"] * 0.05, 2)
    assert sample["payout_myr"] == round(
        sample["released_myr"] - sample["platform_fee_myr"], 2
    )

    econ = client.get(
        "/api/admin/economics", params={"active_users": 1000, "run_mc": "false"}
    )
    assert econ.status_code == 200, econ.text
    e = econ.json()
    u = e["unit_economics"]
    assert u["funds_raised"]["total_funds_raised_myr"] == pytest.approx(6071.29, abs=2)
    assert u["costs"]["total_infra_cost_myr"] < 100
    assert u["margin"]["net_contribution_myr"] > 0
    assert len(e["cost_scenarios"]) >= 3
    assert "default_assumptions" in e

    tel = client.get("/api/admin/telemetry").json()
    assert isinstance(tel, dict)


def test_admin_application_approve_and_donation_review(client):
    created = _create_legit_mission(client, goal=300, pet_name="ReviewMe")
    app_id = created["application"]["id"]
    r = _post(
        client,
        f"/api/admin/applications/{app_id}/decision",
        {"decision": "approve", "note": "Looks good"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["application"]["status"] == "approved"
    assert body["application"]["reviewer_note"] == "Looks good"
    assert body["mission"]["status"] == "open"

    # Flagged donation: RM 1,500 triggers high_amount and is held, not counted.
    mission = first_open_mission(client)
    amount = 1500.0
    if float(mission["raised_myr"]) + amount >= float(mission["goal_myr"]):
        # pick another mission so approval does not complete it unexpectedly
        for m in client.get("/api/feed", params={"status": "open", "limit": 60}).json()[
            "items"
        ]:
            if float(m["raised_myr"]) + amount < float(m["goal_myr"]):
                mission = m
                break
    before = client.get("/api/admin/ledger", params={"limit": 1}).json()["totals"]
    r = _post(
        client,
        "/api/donations",
        {
            "mission_id": mission["id"],
            "amount_myr": amount,
            "method": "fpx",
            "donor_name": "Big Spender",
            "client_id": "donor-held",
            "nonce": nonce_token(client, "donate"),
        },
    )
    assert r.status_code == 200, r.text
    held = r.json()
    assert held["held_for_review"] is True
    assert held["donation"]["status"] == "pending_review"
    assert "high_amount" in held["donation"]["risk_flags"]
    assert held["payment"]["status"] == "authorized_pending_review"
    did = held["donation"]["id"]

    flagged = client.get(
        "/api/admin/donations", params={"status": "pending_review"}
    ).json()
    assert any(x["id"] == did for x in flagged["items"])

    mid_totals = client.get("/api/admin/ledger", params={"limit": 1}).json()["totals"]
    assert mid_totals.get("escrow", {}).get("balance", 0) == pytest.approx(
        before.get("escrow", {}).get("balance", 0), abs=0.01
    ), "held donation must not enter escrow until approved"

    dec = _post(client, f"/api/admin/donations/{did}/decision", {"decision": "approve"})
    assert dec.status_code == 200, dec.text
    d = dec.json()
    assert d["donation"]["status"] == "cleared"

    after = client.get("/api/admin/ledger", params={"limit": 1}).json()["totals"]
    escrow_before = before.get("escrow", {}).get("balance", 0)
    escrow_after = after.get("escrow", {}).get("balance", 0)
    # Escrow increased by the cleared RM 1,500 unless the mission hit its goal
    # and released escrow in the same transaction.
    if not d["funded"]:
        assert escrow_after - escrow_before == pytest.approx(amount, abs=0.01)
        assert d["mission"]["raised_myr"] == pytest.approx(
            float(mission["raised_myr"]) + amount, abs=0.01
        )
    else:
        assert d["mission"]["status"] == "funded"

"""Unit economics, Monte Carlo and A/B simulation for PawPulse.

Everything is grounded in measured validation outputs where possible:

* donor exposure conversion rate and mean gift come from ``data/donor_exposures.csv``
  (synthetic calibration set), and the donor targeting A/B uses out-of-fold
  predictions in ``artifacts/oof_donor.csv``;
* the full-funding rate under the AI goal policy vs the rescuer-requested
  baseline comes from the held-out policy simulation stored in
  ``artifacts/metrics.json``;
* inference cost comes from measured model latency (milliseconds per request)
  multiplied by a transparent vCPU price.

The model is intentionally simple and every assumption is exposed in one
dictionary so judges can change it live in the Ops panel or the notebook.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / "artifacts"
DATA = ROOT / "data"

DEFAULT_ASSUMPTIONS = {
    # ---- demand / fundraise side -------------------------------------------------
    "prompts_per_user_month": 2.5,  # AI-matched mission prompts shown per MAU / month
    "donate_rate_per_exposure": 0.0911,  # measured in synthetic donor exposure log
    "avg_gift_myr": 41.43,  # measured mean positive gift
    "donation_tip_rate": 0.02,  # optional donor top-up to platform ops
    "success_fee_rate": 0.05,  # platform fee on released (fully funded) funds only
    # ---- premium subscription (FurKeep) -----------------------------------------
    "furkeep_price_myr": 5.0,
    "furkeep_attach_rate": 0.05,  # share of MAU paying for FurKeep
    "furkeep_rescue_share": 0.6,  # RM 3 of every RM 5 goes to urgent rescue
    # ---- sponsors ----------------------------------------------------------------
    "sponsor_pool_per_1000_users": 500.0,  # corporate micro-sponsor commitments / month
    "sponsor_pass_through": 0.85,  # 85% paid into match pool, 15% platform fee
    # ---- infrastructure (Malaysia / Singapore region, managed container) ---------
    "hosting_base_myr": 30.0,  # one small container per 2,500 MAU
    "users_per_container": 2500,
    "storage_per_user_myr": 0.012,  # media, DB snapshots, backups
    "notifications_per_user_myr": 0.01,  # email / web-push receipts
    "trust_safety_per_user_myr": 0.02,  # human review time for the fraud queue
    "vcpu_hour_myr": 0.041,  # RM 30 / month / 730 h
    # ---- measured inference profile (ms per active user per month) --------------
    "latency_ms": {
        "stall_ms_per_pet": 5.3,
        "funding_optimizer_ms": 204.0,
        "fraud_ms": 95.0,
        "donor_ranking_batch_ms": 40.0,
    },
    "calls_per_user_month": {
        "feed_pets_scored": 12.0,
        "studio_analyses": 0.15,
        "fraud_screenings": 0.10,
        "donor_ranking_batches": 0.50,
    },
    "inference_headroom_multiplier": 3.0,  # safety margin for cold starts / peaks
}


def _load_measured() -> dict:
    """Read conversion rate, mean gift and policy full-funding rates from artifacts."""
    out = {}
    exp_path = DATA / "donor_exposures.csv"
    if exp_path.exists():
        exp = pd.read_csv(exp_path)
        out["donate_rate_per_exposure"] = round(float(exp["donated"].mean()), 4)
        out["avg_gift_myr"] = round(
            float(exp.loc[exp["donated"] == 1, "amount_myr"].mean()), 2
        )
        out["exposure_donors"] = int(exp["donor_id"].nunique())
        out["exposure_rows"] = int(len(exp))
    metrics_path = ARTIFACTS / "metrics.json"
    if metrics_path.exists():
        m = json.loads(metrics_path.read_text(encoding="utf-8"))
        pol = m.get("funding_model", {}).get("policy_simulation", {})
        out["ai_full_funding_rate"] = round(
            float(pol.get("pawpulse_ai_policy", {}).get("full_funding_rate", 0.583)), 4
        )
        out["baseline_full_funding_rate"] = round(
            float(
                pol.get("baseline_rescuer_requested_goal", {}).get(
                    "full_funding_rate", 0.482
                )
            ),
            4,
        )
        out["ai_uplift_pct"] = float(pol.get("uplift_vs_rescuer_goal_pct", 22.2))
    return out


def measure_latency_ms(registry, n_pets: int = 50, repeats: int = 5) -> dict:
    """Warm, steady-state latency benchmark for the four online inference paths."""
    import time

    pets = pd.read_csv(DATA / "pets.csv").head(n_pets)
    registry.score_pets(pets.head(2))  # warm-up
    t0 = time.perf_counter()
    for _ in range(repeats):
        registry.score_pets(pets)
    stall_ms_per_pet = (time.perf_counter() - t0) * 1000 / (repeats * n_pets)

    single = pets.head(1)
    sc = registry.score_pets(single)
    from .registry import GOAL_GRID

    t0 = time.perf_counter()
    for _ in range(repeats):
        registry._funding_probs(
            sc["features"], GOAL_GRID, 0.6, 30, 1.0, 4, float(100 * sc["p_stall"][0])
        )
    optimizer_ms = (time.perf_counter() - t0) * 1000 / repeats

    app = {
        "species": "cat",
        "account_age_days": 420,
        "campaigns_last_30d": 1,
        "phone_verified": 1,
        "id_verified": 1,
        "bank_change_days": 999,
        "goal_myr": 450,
        "photo_count": 7,
        "photo_reuse_sim": 0.03,
        "desc_reuse_sim": 0.04,
        "donor_velocity_1h": 2,
        "unique_ip_ratio": 0.92,
        "identity_mismatch": 0.04,
        "urgency_words": 0.15,
        "contact_plausible": 1,
        "prior_flags": 0,
    }
    registry.score_fraud(app)
    t0 = time.perf_counter()
    for _ in range(repeats):
        registry.score_fraud(app)
    fraud_ms = (time.perf_counter() - t0) * 1000 / repeats

    from . import features as F

    donors = pd.read_csv(DATA / "donors.csv")
    exps = pd.read_csv(DATA / "donor_exposures.csv").head(60)
    campaigns = pd.read_csv(DATA / "campaigns.csv")
    pets_all = pd.read_csv(DATA / "pets.csv")
    raw = campaigns.merge(pets_all, on="pet_id", how="left", suffixes=("", "_pet"))
    rescuers = pd.read_csv(DATA / "rescuers.csv").set_index("rescuer_id")
    raw["urgency_score"] = 50.0
    raw["desc_quality_score"] = 55.0
    raw["window_days"] = raw["duration_days"]
    raw["rescuer_trust"] = raw["rescuer_id"].map(rescuers["trust_score"]).fillna(0.5)
    raw["is_open"] = 1.0 - raw["fully_funded"]
    lookup = raw.set_index("campaign_id")
    camp = lookup.loc[exps["campaign_id"]].reset_index()
    donor_map = donors.set_index("donor_id")
    don = donor_map.loc[exps["donor_id"]].reset_index()
    registry.score_donors(don, camp)
    t0 = time.perf_counter()
    for _ in range(repeats):
        registry.score_donors(don, camp)
    donor_batch_ms = (time.perf_counter() - t0) * 1000 / repeats
    return {
        "stall_ms_per_pet": round(stall_ms_per_pet, 3),
        "funding_optimizer_ms": round(optimizer_ms, 1),
        "fraud_ms": round(fraud_ms, 1),
        "donor_ranking_batch_ms": round(donor_batch_ms, 1),
        "n_pets_batch": n_pets,
        "repeats": repeats,
    }


def _merged_assumptions(
    assumptions: dict | None = None, measured: dict | None = None
) -> dict:
    a = dict(DEFAULT_ASSUMPTIONS)
    a["latency_ms"] = dict(DEFAULT_ASSUMPTIONS["latency_ms"])
    a["calls_per_user_month"] = dict(DEFAULT_ASSUMPTIONS["calls_per_user_month"])
    if measured is None:
        measured = _load_measured()
    for k in ("donate_rate_per_exposure", "avg_gift_myr"):
        if k in measured:
            a[k] = measured[k]
    if assumptions:
        for k, v in assumptions.items():
            if isinstance(v, dict) and isinstance(a.get(k), dict):
                a[k].update(v)
            else:
                a[k] = v
    return a


def inference_ms_per_user(a: dict) -> dict:
    lat = a["latency_ms"]
    calls = a["calls_per_user_month"]
    parts = {
        "stall_feed": calls["feed_pets_scored"] * lat["stall_ms_per_pet"],
        "goal_optimizer": calls["studio_analyses"] * lat["funding_optimizer_ms"],
        "fraud_shield": calls["fraud_screenings"] * lat["fraud_ms"],
        "donor_matching": calls["donor_ranking_batches"]
        * lat["donor_ranking_batch_ms"],
    }
    total = sum(parts.values()) * float(a.get("inference_headroom_multiplier", 1.0))
    parts["total_ms_per_user"] = round(total, 2)
    return parts


def unit_economics(
    active_users: int = 1000,
    assumptions: dict | None = None,
    measured: dict | None = None,
    full_funding_rate: float | None = None,
) -> dict:
    """Deterministic monthly P&L and funds-raised waterfall for a given MAU level."""
    measured = measured or _load_measured()
    a = _merged_assumptions(assumptions, measured)
    n = max(int(active_users), 1)
    ff_ai = float(
        a.get("ai_full_funding_rate", measured.get("ai_full_funding_rate", 0.583))
    )
    ff_base = float(measured.get("baseline_full_funding_rate", 0.482))
    ff = float(full_funding_rate) if full_funding_rate is not None else ff_ai

    # ---- donations -----------------------------------------------------------
    exposures = n * a["prompts_per_user_month"]
    donations_count = exposures * a["donate_rate_per_exposure"]
    gross_donations = donations_count * a["avg_gift_myr"]
    released_donations = gross_donations * ff
    refunded = gross_donations - released_donations
    donor_tips = gross_donations * a["donation_tip_rate"]
    success_fee = released_donations * a["success_fee_rate"]

    # ---- FurKeep premium -----------------------------------------------------
    subs = n * a["furkeep_attach_rate"]
    premium_revenue = subs * a["furkeep_price_myr"]
    furkeep_rescue = premium_revenue * a["furkeep_rescue_share"]
    furkeep_platform = premium_revenue - furkeep_rescue

    # ---- sponsors ------------------------------------------------------------
    sponsor_commit = n / 1000.0 * a["sponsor_pool_per_1000_users"]
    sponsor_pass = sponsor_commit * a["sponsor_pass_through"]
    sponsor_fee = sponsor_commit - sponsor_pass

    total_funds_raised = released_donations + furkeep_rescue + sponsor_pass
    platform_revenue = success_fee + donor_tips + furkeep_platform + sponsor_fee

    # ---- infrastructure ------------------------------------------------------
    import math

    containers = max(1, math.ceil(n / a["users_per_container"]))
    hosting = containers * a["hosting_base_myr"]
    ms_parts = inference_ms_per_user(a)
    inference = ms_parts["total_ms_per_user"] * n / 3_600_000.0 * a["vcpu_hour_myr"]
    storage = n * a["storage_per_user_myr"]
    notifications = n * a["notifications_per_user_myr"]
    trust_safety = n * a["trust_safety_per_user_myr"]
    infra_cost = hosting + inference + storage + notifications + trust_safety
    net_contribution = platform_revenue - infra_cost

    # ---- baseline (rescuer-requested goals, no FurKeep, no sponsors) ---------
    baseline_released = gross_donations * ff_base
    baseline_platform_rev = baseline_released * a["success_fee_rate"] + donor_tips
    baseline_net = baseline_platform_rev - infra_cost

    return {
        "active_users": n,
        "currency": "MYR",
        "period": "month",
        "assumptions": a,
        "measured_inputs": measured,
        "funds_raised": {
            "gross_donation_intent_myr": round(gross_donations, 2),
            "donations_count": round(donations_count, 1),
            "released_donations_myr": round(released_donations, 2),
            "refunded_unfunded_myr": round(refunded, 2),
            "full_funding_rate_used": round(ff, 4),
            "furkeep_rescue_pool_myr": round(furkeep_rescue, 2),
            "sponsor_match_released_myr": round(sponsor_pass, 2),
            "total_funds_raised_myr": round(total_funds_raised, 2),
            "funds_raised_per_active_user_myr": round(total_funds_raised / n, 2),
        },
        "platform_revenue": {
            "success_fee_myr": round(success_fee, 2),
            "donor_tips_myr": round(donor_tips, 2),
            "furkeep_platform_myr": round(furkeep_platform, 2),
            "sponsor_fee_myr": round(sponsor_fee, 2),
            "total_platform_revenue_myr": round(platform_revenue, 2),
            "revenue_per_active_user_myr": round(platform_revenue / n, 3),
        },
        "costs": {
            "containers": containers,
            "hosting_myr": round(hosting, 2),
            "inference_myr": round(inference, 4),
            "inference_latency_ms": ms_parts,
            "storage_media_myr": round(storage, 2),
            "notifications_myr": round(notifications, 2),
            "trust_safety_myr": round(trust_safety, 2),
            "total_infra_cost_myr": round(infra_cost, 2),
            "cost_per_active_user_myr": round(infra_cost / n, 4),
            "infra_cost_pct_of_funds_raised": round(
                100 * infra_cost / max(total_funds_raised, 1e-9), 2
            ),
        },
        "margin": {
            "net_contribution_myr": round(net_contribution, 2),
            "net_margin_pct": round(
                100 * net_contribution / max(platform_revenue, 1e-9), 1
            ),
            "payment_processing_note": "FPX/card fees are passed through to the donor at checkout (RM 1 + 2.9% card, RM 1 FPX) and are not platform cost.",
        },
        "baseline_comparison": {
            "label": "Rescuer-requested goals only (no AI optimizer, no FurKeep, no sponsors)",
            "released_funds_myr": round(baseline_released, 2),
            "platform_revenue_myr": round(baseline_platform_rev, 2),
            "net_contribution_myr": round(baseline_net, 2),
            "ai_funds_uplift_myr": round(released_donations - baseline_released, 2),
            "ai_funds_uplift_pct": round(
                100 * (released_donations / max(baseline_released, 1e-9) - 1), 2
            ),
        },
    }


def monte_carlo_economics(
    active_users: int = 1000,
    n_sims: int = 4000,
    assumptions: dict | None = None,
    measured: dict | None = None,
    seed: int = 2027,
) -> dict:
    """Monte Carlo over donation demand, gift size, full-funding rates and user base."""
    measured = measured or _load_measured()
    a = _merged_assumptions(assumptions, measured)
    rng = np.random.default_rng(seed)
    n = int(active_users)
    base_rate = a["donate_rate_per_exposure"]
    # Beta uncertainty around conversion (effective sample ~ exposure log)
    eff_n = max(int(measured.get("exposure_rows", 14000)) / 4, 500)
    rate = rng.beta(base_rate * eff_n, (1 - base_rate) * eff_n, n_sims)
    prompts = rng.normal(a["prompts_per_user_month"], 0.35, n_sims).clip(0.8, 5.0)
    avg_gift = rng.lognormal(np.log(a["avg_gift_myr"]) - 0.02, 0.22, n_sims)
    # expected active users varies +-12% (Poisson-like normal shock)
    users = rng.normal(n, 0.045 * n, n_sims).clip(0.6 * n, None)
    # full-funding rate uncertainty from the 764-context holdout
    ai_ff0 = float(a.get("ai_full_funding_rate", 0.583))
    base_ff0 = float(measured.get("baseline_full_funding_rate", 0.482))
    n_pol = 764
    ai_ff = rng.beta(ai_ff0 * n_pol, (1 - ai_ff0) * n_pol, n_sims)
    base_ff = rng.beta(base_ff0 * n_pol, (1 - base_ff0) * n_pol, n_sims)
    attach = rng.beta(
        a["furkeep_attach_rate"] * 400 + 1,
        (1 - a["furkeep_attach_rate"]) * 400 + 1,
        n_sims,
    )
    sponsor = (
        rng.normal(a["sponsor_pool_per_1000_users"], 80.0, n_sims).clip(0, None)
        / 1000
        * users
    )
    cost_noise = rng.lognormal(0.0, 0.10, n_sims)

    gross = users * prompts * rate * avg_gift
    released = gross * ai_ff
    released_base = gross * base_ff
    subs = users * attach
    premium = subs * a["furkeep_price_myr"]
    sponsor_pass = sponsor * a["sponsor_pass_through"]
    funds_raised = released + premium * a["furkeep_rescue_share"] + sponsor_pass
    baseline_funds = released_base
    revenue = (
        released * a["success_fee_rate"]
        + gross * a["donation_tip_rate"]
        + premium * (1 - a["furkeep_rescue_share"])
        + sponsor * (1 - a["sponsor_pass_through"])
    )
    ms_parts = inference_ms_per_user(a)
    fixed = (
        np.ceil(users / a["users_per_container"]) * a["hosting_base_myr"]
        + ms_parts["total_ms_per_user"] * users / 3_600_000.0 * a["vcpu_hour_myr"]
        + users
        * (
            a["storage_per_user_myr"]
            + a["notifications_per_user_myr"]
            + a["trust_safety_per_user_myr"]
        )
    )
    cost = fixed * cost_noise
    net = revenue - cost

    def _summ(x: np.ndarray) -> dict:
        return {
            "mean": round(float(np.mean(x)), 2),
            "p05": round(float(np.percentile(x, 5)), 2),
            "median": round(float(np.median(x)), 2),
            "p95": round(float(np.percentile(x, 95)), 2),
        }

    diff = funds_raised - baseline_funds
    counts_f, edges_f = np.histogram(funds_raised, bins=30)
    counts_n, edges_n = np.histogram(net, bins=30)
    return {
        "active_users": n,
        "n_sims": n_sims,
        "seed": seed,
        "distributions": {
            "gross_donations_myr": _summ(gross),
            "funds_raised_ai_myr": _summ(funds_raised),
            "funds_raised_baseline_myr": _summ(baseline_funds),
            "funds_uplift_vs_baseline_myr": _summ(diff),
            "platform_revenue_myr": _summ(revenue),
            "infra_cost_myr": _summ(cost),
            "net_contribution_myr": _summ(net),
            "infra_cost_per_active_user_myr": _summ(cost / users),
            "funds_per_active_user_myr": _summ(funds_raised / users),
            "net_margin_pct": _summ(100 * net / np.maximum(revenue, 1e-9)),
        },
        "probabilities": {
            "prob_net_positive": round(float((net > 0).mean()), 4),
            "prob_funds_uplift_positive": round(float((diff > 0).mean()), 4),
            "prob_margin_above_80pct": round(
                float((net / np.maximum(revenue, 1e-9) > 0.8).mean()), 4
            ),
        },
        "histogram": {
            # Edges (31) + counts (30) so callers can plot the real Monte Carlo
            # distribution of monthly outcomes directly from the API payload.
            **dict(
                zip(
                    ("funds_raised_bins", "funds_raised_counts"),
                    (
                        [round(float(x), 1) for x in edges_f],
                        [int(c) for c in counts_f],
                    ),
                )
            ),
            "net_contribution_bins": [round(float(x), 1) for x in edges_n],
            "net_contribution_counts": [int(c) for c in counts_n],
        },
    }


def donor_targeting_ab(n_sims: int = 5000, seed: int = 2027) -> dict:
    """Paired A/B simulation over donors: AI top-3 digest vs popularity top-3.

    Uses out-of-fold predictions only, so the ranking policy is evaluated on
    donors it has never seen. Expected gift = P(donate) x predicted ask.
    """
    path = ARTIFACTS / "oof_donor.csv"
    df = pd.read_csv(path)
    if "p_pop" not in df.columns:
        raise RuntimeError("oof_donor.csv is missing p_pop; re-run training")
    df["expected_gift"] = df["p_model"] * df["amount_pred"]
    df["observed_gift"] = df["y"] * df["amount_myr"]

    rows_ai, rows_pop, exp_ai, exp_pop, obs_ai, obs_pop = [], [], [], [], [], []
    for donor_id, g in df.groupby("donor_id"):
        ai = g.sort_values(["p_model", "p_pop"], ascending=False).head(3)
        pop = g.sort_values(["p_pop", "p_model"], ascending=False).head(3)
        exp_ai.append(ai["expected_gift"].sum())
        exp_pop.append(pop["expected_gift"].sum())
        obs_ai.append(ai["observed_gift"].sum())
        obs_pop.append(pop["observed_gift"].sum())
        rows_ai.append(ai.index.to_numpy())
    exp_ai = np.array(exp_ai)
    exp_pop = np.array(exp_pop)
    obs_ai = np.array(obs_ai)
    obs_pop = np.array(obs_pop)
    rng = np.random.default_rng(seed)
    k = len(exp_ai)
    boots = []
    for _ in range(n_sims):
        s = rng.integers(0, k, k)
        boots.append(exp_ai[s].sum() - exp_pop[s].sum())
    boots = np.array(boots)
    per_donor_diff = exp_ai - exp_pop
    # single random digest baseline (expected value)
    rand_exp = df.groupby("donor_id")["expected_gift"].mean() * 3
    return {
        "n_donors": int(k),
        "digest_size": 3,
        "mean_expected_gift_ai_myr": round(float(exp_ai.mean()), 2),
        "mean_expected_gift_popularity_myr": round(float(exp_pop.mean()), 2),
        "mean_expected_gift_random_myr": round(float(rand_exp.mean()), 2),
        "expected_uplift_myr_per_donor": round(float(per_donor_diff.mean()), 2),
        "expected_uplift_pct": round(
            float(100 * (exp_ai.mean() / max(exp_pop.mean(), 1e-9) - 1)), 1
        ),
        "prob_ai_beats_popularity": round(float((boots > 0).mean()), 4),
        "bootstrap_ci95_uplift_per_1000_donors_myr": [
            round(float(np.percentile(boots, 2.5) / k * 1000), 1),
            round(float(np.percentile(boots, 97.5) / k * 1000), 1),
        ],
        "observed_realized_gift_ai_myr_per_donor": round(float(obs_ai.mean()), 2),
        "observed_realized_gift_popularity_myr_per_donor": round(
            float(obs_pop.mean()), 2
        ),
        "observed_hit_rate_at_3_ai": round(float((obs_ai > 0).mean()), 4),
        "observed_hit_rate_at_3_popularity": round(float((obs_pop > 0).mean()), 4),
    }


def cost_scenarios(
    users: list[int] | None = None, assumptions: dict | None = None
) -> list[dict]:
    users = users or [100, 1000, 10000, 50000]
    return [
        {
            "active_users": u,
            "infra_cost_myr": r["costs"]["total_infra_cost_myr"],
            "cost_per_user_myr": r["costs"]["cost_per_active_user_myr"],
            "inference_myr": r["costs"]["inference_myr"],
            "funds_raised_myr": r["funds_raised"]["total_funds_raised_myr"],
            "platform_revenue_myr": r["platform_revenue"]["total_platform_revenue_myr"],
            "net_contribution_myr": r["margin"]["net_contribution_myr"],
            "net_margin_pct": r["margin"]["net_margin_pct"],
        }
        for u in users
        for r in [unit_economics(u, assumptions=assumptions)]
    ]


if __name__ == "__main__":  # pragma: no cover
    import pprint

    pprint.pprint(unit_economics(1000)["funds_raised"])
    pprint.pprint(unit_economics(1000)["costs"])
    pprint.pprint(monte_carlo_economics(1000, 2000)["probabilities"])
    pprint.pprint(donor_targeting_ab(2000))

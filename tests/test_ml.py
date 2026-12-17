"""ML artifact, validation-metric and live-inference tests (no web server)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.ml import economics as E
from src.ml.registry import ModelRegistry

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"

REQUIRED_ARTIFACTS = [
    "stall_lgbm.joblib",
    "text_svd.joblib",
    "funding_clf.joblib",
    "donor_clf.joblib",
    "donor_amount_reg.joblib",
    "fraud_clf.joblib",
    "fraud_iforest.joblib",
    "fraud_thresholds.joblib",
    "metrics.json",
    "oof_stall.csv",
    "oof_funding.csv",
    "oof_donor.csv",
    "oof_fraud.csv",
]


@pytest.fixture(scope="module")
def metrics():
    return json.loads((ART / "metrics.json").read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# Artifacts & validation metrics
# --------------------------------------------------------------------------
def test_all_artifacts_and_data_exist():
    for name in REQUIRED_ARTIFACTS:
        p = ART / name
        assert p.exists() and p.stat().st_size > 0, f"missing artifact {name}"
    for name in [
        "rescuers.csv",
        "pets.csv",
        "campaigns.csv",
        "donors.csv",
        "donor_exposures.csv",
        "fraud_applications.csv",
    ]:
        p = ROOT / "data" / name
        assert p.exists() and p.stat().st_size > 0, f"missing data file {name}"


def test_metrics_stall_model_is_validated_and_beats_baselines(metrics):
    s = metrics["stall_model"]
    models = s["models"]
    main = models["lgbm_main"]
    heuristic, logreg = models["heuristic"], models["logreg"]
    # Grouped CV: grouped by rescuer so the same rescuer never spans folds.
    assert main["n"] == 9000
    assert main["roc_auc"] > 0.72
    assert main["pr_auc"] > 0.45
    assert 0.0 <= main["brier"] <= 0.25
    assert main["ece_10bin"] < 0.05, "calibration must be checked (ECE < 0.05)"
    assert main["fold_auc_std"] < 0.05
    # Main LightGBM + SVD model beats both the heuristic and logistic baseline.
    assert main["roc_auc"] > heuristic["roc_auc"]
    assert main["pr_auc"] > heuristic["pr_auc"]
    assert main["brier"] < heuristic["brier"]
    assert main["roc_auc"] > logreg["roc_auc"]
    assert main["pr_auc"] > logreg["pr_auc"]
    assert main["brier"] < logreg["brier"]
    assert main["ece_10bin"] < logreg["ece_10bin"]
    # Chronological holdout (later listings) confirms generalisation.
    th = s["temporal_holdout"]
    assert th["n"] == 1738 and th["n_train"] == 7262
    assert th["roc_auc"] > 0.72
    assert th["brier"] < 0.25
    assert len(s["top_features"]) >= 5
    assert "error_analysis" in s


def test_metrics_funding_model_and_policy_simulation(metrics):
    f = metrics["funding_model"]
    main = f["hybrid_ensemble_main"]
    assert main["n"] == 2900
    assert main["roc_auc"] > 0.74
    assert main["pr_auc"] > 0.70
    assert main["pr_auc"] > f["logistic_baseline"]["pr_auc"]
    assert main["pr_auc"] > f["lgbm_only"]["pr_auc"]
    assert main["roc_auc"] >= f["logistic_baseline"]["roc_auc"]
    assert main["roc_auc"] >= f["lgbm_only"]["roc_auc"]
    assert 0.0 < main["brier"] < 0.30
    assert main["brier"] < f["constant_baseline_brier"]
    assert main["ece_10bin"] < 0.05
    ps = f["policy_simulation"]
    ai = ps["pawpulse_ai_policy"]
    req = ps["baseline_rescuer_requested_goal"]
    heur = ps["baseline_heuristic_goal"]
    oracle = ps["oracle_upper_bound"]
    assert ai["mean_released_myr"] > req["mean_released_myr"] > 0
    assert ai["mean_released_myr"] > heur["mean_released_myr"]
    assert oracle["mean_released_myr"] > ai["mean_released_myr"], (
        "AI must not exceed oracle"
    )
    assert ai["full_funding_rate"] > req["full_funding_rate"]
    assert ps["uplift_vs_rescuer_goal_myr_per_campaign"] > 0
    assert ps["uplift_vs_rescuer_goal_pct"] > 10.0
    ci = ps["uplift_bootstrap_95ci_myr"]
    assert ci[0] > 0, "bootstrap CI of AI uplift should exclude zero"
    mc = f["monte_carlo_1000_campaigns_month"]
    assert mc["pawpulse_ai_released_myr"] > mc["baseline_rescuer_released_myr"]
    assert mc["median_extra_funds_myr"] > 0
    assert mc["ci95_extra_funds_myr"][0] > 0
    assert mc["prob_ai_beats_baseline"] >= 0.9


def test_metrics_donor_model_and_ranking_baselines(metrics):
    d = metrics["donor_model"]
    main = d["hybrid_ensemble_main"]
    assert main["n"] == 14000
    assert main["roc_auc"] >= 0.68
    assert main["pr_auc"] > 0.15
    assert main["roc_auc"] >= d["logistic_baseline"]["roc_auc"] - 0.01
    rk = d["ranking"]
    assert rk["p_model"]["ndcg_at_3"] > rk["p_pop"]["ndcg_at_3"]
    assert rk["p_model"]["hit_rate_at_3"] > rk["p_pop"]["hit_rate_at_3"]
    assert rk["p_model"]["hit_rate_at_3"] > 0.40
    assert rk["p_model"]["ndcg_at_3"] >= rk["p_base"]["ndcg_at_3"]
    am = d["amount_model"]
    assert am["mae_myr_donors_only"] < am["baseline_mae_myr_donors_only"] * 0.8
    assert am["mae_myr_donors_only"] < am["mean_actual_gift"]
    assert d["precision_top_decile"] >= d["precision_top_decile_baseline"] - 0.01


def test_metrics_fraud_model_and_operating_points(metrics):
    fr = metrics["fraud_model"]
    hyb = fr["hybrid_main_0.9_ensemble_0.1_iforest"]
    assert hyb["pr_auc"] > 0.35 and 0.80 < hyb["roc_auc"] <= 1.0
    # Hybrid must beat the unsupervised baseline and match the supervised one.
    assert hyb["pr_auc"] > fr["isolation_forest_unsupervised"]["pr_auc"]
    assert hyb["pr_auc"] >= fr["lgbm_only"]["pr_auc"] - 0.01
    assert hyb["pr_auc"] >= fr["logistic_baseline"]["pr_auc"] - 0.01
    assert hyb["n"] == 5000 and hyb["positive_rate"] == pytest.approx(0.0668, abs=0.002)
    thr = fr["production_thresholds"]
    assert 0.0 < thr["review_prob"] < thr["block_prob"] < 1.0
    assert 0.005 < thr["flagged_block_rate"] < 0.2
    assert hyb["precision_at_block"] >= 0.70
    assert hyb["recall_at_block"] > 0.1
    assert not np.isnan(hyb["roc_auc"])


# --------------------------------------------------------------------------
# Live inference via ModelRegistry
# --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def reg():
    return ModelRegistry.instance()


def test_registry_loads_and_scores_pet_batch(reg):
    pets = pd.read_csv(ROOT / "data" / "pets.csv").head(25)
    out = reg.score_pets(pets)
    p = np.asarray(out["p_stall"], dtype=float)
    assert p.shape == (25,)
    assert np.all((p >= 0) & (p <= 1))
    assert "features" in out and len(out["features"]) == 25


def test_registry_goal_optimizer_respects_probability_floor(reg):
    from conftest import LEGIT_PAYLOAD

    pet = {
        "Type": LEGIT_PAYLOAD["species"],
        "Age": LEGIT_PAYLOAD["age_months"],
        "Breed1": LEGIT_PAYLOAD["breed"],
        "Gender": LEGIT_PAYLOAD["gender"],
        "Health": LEGIT_PAYLOAD["health"],
        "Vaccinated": LEGIT_PAYLOAD["vaccinated"],
        "Dewormed": LEGIT_PAYLOAD["dewormed"],
        "Sterilized": LEGIT_PAYLOAD["sterilized"],
        "Fee": LEGIT_PAYLOAD["fee"],
        "State": LEGIT_PAYLOAD["state"],
        "VideoAmt": LEGIT_PAYLOAD["video_amt"],
        "PhotoAmt": LEGIT_PAYLOAD["photo_amt"],
        "Description": LEGIT_PAYLOAD["description"],
        "Quantity": 1,
    }
    res = reg.score_campaign(
        pet,
        requested_goal=450,
        duration_days=30,
        sponsor_match=1.0,
        rescuer_trust=0.82,
    )
    assert 100 <= res["suggested_goal_myr"] <= 5000
    assert 0.0 <= res["p_stall"] <= 1.0
    assert 0.55 <= res["suggested_p_full"] <= 1.0
    curve = res["curve"]
    goals = curve["goal"]
    assert len(goals) == 50 and goals == sorted(goals)
    assert goals[0] == 100.0 and goals[-1] == 5000.0
    assert len(curve["p_full"]) == len(curve["expected_released"]) == 50
    assert all(0.0 <= x <= 1.0 for x in curve["p_full"])
    # AI goal must yield at least as much expected released funds as requested.
    assert (
        res["expected_released_myr"] >= res["requested"]["expected_released_myr"] - 1e-6
    )
    req_p = res["requested"]["p_full"]
    assert req_p >= 0.0 and req_p <= 1.0
    assert (
        "expected_days_to_goal" in res and "expected_days_to_goal" in res["requested"]
    )
    assert len(res["priority_reasons"]) >= 1
    assert len(res["suggestions"]) >= 1
    for s in res["suggestions"]:
        assert {
            "label",
            "detail",
            "p_full_delta_pp",
            "expected_released_delta_myr",
            "new_p_full",
        } <= set(s)


def test_registry_fraud_tiers_and_explanations(reg):
    from conftest import LEGIT_PAYLOAD, REDFLAG_PAYLOAD

    def fin(p, verified):
        return {
            "species": "cat" if p["species"] == 2 else "dog",
            "account_age_days": p["account_age_days"],
            "campaigns_last_30d": p["campaigns_last_30d"],
            "phone_verified": 1.0 if p["phone_verified"] else 0.0,
            "id_verified": 1.0 if p["id_verified"] else 0.0,
            "bank_change_days": p["bank_change_days"],
            "goal_myr": p["requested_goal"],
            "photo_count": p["photo_amt"],
            "photo_reuse_sim": p["photo_reuse_sim"],
            "desc_reuse_sim": 0.0,
            "donor_velocity_1h": p["donor_velocity_1h"],
            "unique_ip_ratio": p["unique_ip_ratio"],
            "identity_mismatch": p["identity_mismatch"],
            "urgency_words": 0.0,
            "contact_plausible": 1.0 if verified else 0.0,
            "prior_flags": p["prior_flags"],
        }

    legit = reg.score_fraud(fin(LEGIT_PAYLOAD, True))
    red = reg.score_fraud(fin(REDFLAG_PAYLOAD, False))
    assert legit["tier"] == "allow" and legit["decision"] == "ALLOW"
    assert red["tier"] == "block" and red["decision"] == "BLOCK & ESCALATE"
    assert red["risk_score"] > legit["risk_score"] + 40
    assert red["thresholds"]["review"] < red["thresholds"]["block"]
    assert len(red["rule_hits"]) >= 3
    assert any(v is False for v in red["rule_pass"].values())
    assert len(red["reasons"]) >= 1
    assert isinstance(legit["features_used"], dict)
    # Every explanation reason is human-readable text.
    assert all(isinstance(r, str) and len(r) > 4 for r in legit["reasons"])


def test_registry_fraud_batch_matches_single(reg):
    apps = [
        {"species": "cat", "account_age_days": 200, "goal_myr": 500},
        {
            "species": "dog",
            "account_age_days": 1,
            "goal_myr": 4800,
            "campaigns_last_30d": 6,
        },
    ]
    batch = reg.score_fraud_batch(apps)
    assert len(batch) == 2
    assert batch[1]["risk_score"] > batch[0]["risk_score"]
    assert reg.score_fraud_batch([]) == []
    single = reg.score_fraud(apps[0])
    assert single["risk_score"] == batch[0]["risk_score"]


def test_registry_donor_scoring_shapes(reg):
    donors = pd.read_csv(ROOT / "data" / "donors.csv").head(10)
    pets = pd.read_csv(ROOT / "data" / "pets.csv").head(10)
    rescuers = pd.read_csv(ROOT / "data" / "rescuers.csv").set_index("rescuer_id")
    raw = pd.read_csv(ROOT / "data" / "campaigns.csv").head(10)
    campaigns = pd.DataFrame(
        {
            "campaign_id": raw["campaign_id"].to_numpy(),
            "Type": pets["Type"].to_numpy(dtype=int),
            "State": pets["State"].astype(str).to_numpy(),
            "goal_myr": raw["goal_myr"].to_numpy(dtype=float),
            "raised_myr": raw["raised_myr"].to_numpy(dtype=float),
            "sponsor_match": raw["sponsor_match"].to_numpy(dtype=float),
            "urgency_score": np.full(10, 50.0),
            "desc_quality_score": np.full(10, 60.0),
            "window_days": raw["duration_days"].to_numpy(dtype=float),
            "PhotoAmt": pets["PhotoAmt"].to_numpy(dtype=float),
            "rescuer_trust": rescuers["trust_score"]
            .reindex(pets["RescuerID"])
            .to_numpy(dtype=float),
            "is_open": np.ones(10),
        }
    )
    out = reg.score_donors(donors, campaigns)
    assert out["p_donate"].shape == (10,)
    assert np.all((out["p_donate"] >= 0) & (out["p_donate"] <= 1))
    assert np.all(out["predicted_amount_myr"] > 0)
    assert set(out["recommended_ask_myr"]).issubset(
        {10.0, 15.0, 20.0, 30.0, 50.0, 75.0, 100.0}
    )


def test_registry_telemetry_records_inference_timings(reg):
    reg.score_fraud({"account_age_days": 100, "goal_myr": 400})
    t = reg.telemetry()
    stats = t["inference_stats"]
    assert "fraud_model" in stats and stats["fraud_model"]["calls"] >= 1
    assert stats["fraud_model"]["avg_ms"] > 0
    assert t["total_model_calls"] >= 1
    assert t["total_artifacts_mb"] > 0


# --------------------------------------------------------------------------
# Economics, Monte Carlo and A/B simulation
# --------------------------------------------------------------------------
def test_unit_economics_1000_users_has_positive_margin_and_uplift():
    u = E.unit_economics(1000)
    funds = u["funds_raised"]
    rev = u["platform_revenue"]
    costs = u["costs"]
    margin = u["margin"]
    assert funds["donations_count"] == pytest.approx(227.8, abs=0.5)
    assert funds["gross_donation_intent_myr"] == pytest.approx(9435.68, abs=1.0)
    assert funds["total_funds_raised_myr"] == pytest.approx(6071.29, abs=2.0)
    assert rev["total_platform_revenue_myr"] == pytest.approx(638.53, abs=2.0)
    assert costs["total_infra_cost_myr"] == pytest.approx(72.0, abs=0.5)
    assert costs["inference_myr"] < 1.0, (
        "classical CPU models must keep inference ~free"
    )
    assert costs["cost_per_active_user_myr"] < 0.15
    assert costs["infra_cost_pct_of_funds_raised"] < 3.0
    assert costs["infra_cost_pct_of_funds_raised"] > 0.0
    assert margin["net_contribution_myr"] > 0
    assert margin["net_margin_pct"] > 80.0
    base = u["baseline_comparison"]
    assert base["ai_funds_uplift_myr"] > 0 and base["ai_funds_uplift_pct"] > 10.0


def test_cost_scenarios_scale_sublinearly():
    rows = E.cost_scenarios([100, 1000, 10000, 50000])
    assert [r["active_users"] for r in rows] == [100, 1000, 10000, 50000]
    for r in rows:
        assert r["net_contribution_myr"] > 0
        assert r["net_margin_pct"] > 0
    # Cost per user falls as fixed hosting is amortised over more users.
    assert (
        rows[0]["cost_per_user_myr"]
        > rows[1]["cost_per_user_myr"]
        > rows[2]["cost_per_user_myr"]
    )
    assert rows[2]["cost_per_user_myr"] == pytest.approx(
        rows[3]["cost_per_user_myr"], abs=0.01
    )


def test_monte_carlo_economics_distributions():
    mc = E.monte_carlo_economics(1000, 400)
    keys = {
        "gross_donations_myr",
        "funds_raised_ai_myr",
        "funds_raised_baseline_myr",
        "funds_uplift_vs_baseline_myr",
        "platform_revenue_myr",
        "infra_cost_myr",
        "net_contribution_myr",
    }
    assert keys <= set(mc["distributions"].keys())
    for k in keys:
        d = mc["distributions"][k]
        assert d["p05"] <= d["median"] <= d["p95"]
    assert mc["distributions"]["funds_raised_ai_myr"]["median"] > 5000
    assert mc["probabilities"]["prob_net_positive"] > 0.95
    assert mc["probabilities"]["prob_funds_uplift_positive"] > 0.95
    assert len(mc["histogram"]["funds_raised_bins"]) == 31
    assert len(mc["histogram"]["net_contribution_bins"]) == 31
    assert len(mc["histogram"]["funds_raised_counts"]) == 30
    assert sum(mc["histogram"]["funds_raised_counts"]) == mc["n_sims"]


def test_donor_targeting_ab_simulation():
    ab = E.donor_targeting_ab(600)
    assert ab["mean_expected_gift_ai_myr"] > ab["mean_expected_gift_popularity_myr"]
    assert ab["mean_expected_gift_popularity_myr"] > ab["mean_expected_gift_random_myr"]
    assert ab["expected_uplift_pct"] > 20.0
    assert ab["prob_ai_beats_popularity"] >= 0.95
    ci = ab["bootstrap_ci95_uplift_per_1000_donors_myr"]
    assert ci[0] > 0 and ci[1] > ci[0]


def test_measured_latency_is_recorded(reg):
    costs = E.unit_economics(1000)["costs"]
    lat = costs["inference_latency_ms"]
    assert lat["stall_feed"] > 0 and lat["goal_optimizer"] > 0
    assert lat["fraud_shield"] > 0 and lat["donor_matching"] > 0
    assert lat["total_ms_per_user"] > 0
    bench = reg.benchmark_latency(8)
    assert bench["stall_ms_per_pet"] > 0
    assert bench["funding_optimizer_ms"] > 0
    assert bench["fraud_ms"] > 0

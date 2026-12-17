"""Model registry: loads trained artifacts and serves all online inference.

Every product feature (feed ranking, campaign goal optimisation, donor
matching, fraud screening, ask-ladder pricing) goes through this class, so the
Kaggle notebook and the live app use exactly the same models and features.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import features as F

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / "artifacts"
GOAL_GRID = np.arange(100.0, 5001.0, 50.0)
ASK_TIERS = np.array([10.0, 15.0, 20.0, 30.0, 50.0, 75.0, 100.0])

FRAUD_FEATURE_LABELS = {
    "account_age_days": "new account age",
    "campaigns_last_30d": "campaign burst in last 30 days",
    "phone_verified": "phone not verified",
    "id_verified": "identity not verified",
    "bank_change_days": "recent bank-account change",
    "goal_myr": "high goal amount",
    "photo_count": "zero photos",
    "photo_reuse_sim": "photo reuse similarity",
    "desc_reuse_sim": "description reuse similarity",
    "donor_velocity_1h": "donation velocity spike",
    "unique_ip_ratio": "donations concentrated on few IPs",
    "identity_mismatch": "identity / contact mismatch",
    "urgency_words": "manipulative urgency wording",
    "contact_plausible": "implausible contact details",
    "prior_flags": "prior fraud reports",
    "is_cat": "species profile",
}

DESCRIPTION_UPGRADE = (
    " Vaccinated, dewormed and sterilised. Very affectionate, playful and good with children and other pets."
    " Litter trained and indoor habits established. Adoption fee covers a basic health check."
    " DM us to arrange a meet-and-greet."
)


class ModelRegistry:
    """Thread-safe singleton that owns the fitted models and inference counters."""

    _instance: "ModelRegistry | None" = None
    _lock = threading.Lock()

    def __init__(self, artifacts_dir: Path | str | None = None):
        self.dir = Path(artifacts_dir) if artifacts_dir else ARTIFACTS
        self.stall = joblib.load(self.dir / "stall_lgbm.joblib")
        self.svd = joblib.load(self.dir / "text_svd.joblib")
        self.funding = joblib.load(self.dir / "funding_clf.joblib")
        self.donor = joblib.load(self.dir / "donor_clf.joblib")
        self.donor_amount = joblib.load(self.dir / "donor_amount_reg.joblib")
        self.fraud = joblib.load(self.dir / "fraud_clf.joblib")
        self.fraud_iforest = joblib.load(self.dir / "fraud_iforest.joblib")
        self.fraud_thresholds = joblib.load(self.dir / "fraud_thresholds.joblib")
        self.metrics = json.loads(
            (self.dir / "metrics.json").read_text(encoding="utf-8")
        )
        self.model_files = sorted([p.name for p in self.dir.glob("*.joblib")])
        self._stats = {}
        self._stats_lock = threading.Lock()
        self._t_start = time.time()

    @classmethod
    def instance(cls) -> "ModelRegistry":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    # ------------------------------------------------------------------ utils
    def _record(self, name: str, ms: float):
        with self._stats_lock:
            s = self._stats.setdefault(name, {"calls": 0, "total_ms": 0.0})
            s["calls"] += 1
            s["total_ms"] += ms

    def telemetry(self) -> dict:
        with self._stats_lock:
            stats = {
                k: {
                    "calls": v["calls"],
                    "avg_ms": round(v["total_ms"] / max(v["calls"], 1), 3),
                    "total_ms": round(v["total_ms"], 2),
                }
                for k, v in self._stats.items()
            }
        total_calls = sum(v["calls"] for v in stats.values())
        total_ms = sum(v["total_ms"] for v in stats.values())
        sizes = {
            f: round((self.dir / f).stat().st_size / 1e6, 3)
            for f in self.model_files
            if (self.dir / f).exists()
        }
        return {
            "inference_stats": stats,
            "total_model_calls": total_calls,
            "avg_inference_ms": round(total_ms / max(total_calls, 1), 3),
            "model_artifacts_mb": sizes,
            "total_artifacts_mb": round(sum(sizes.values()), 2),
            "uptime_seconds": round(time.time() - self._t_start, 1),
        }

    # -------------------------------------------------------------- stall ML
    def score_pets(self, pets: pd.DataFrame) -> dict:
        """Batch urgency inference. Returns feature frame + probabilities + drivers."""
        t0 = time.perf_counter()
        pets_n = F.normalize_pet_input(pets)
        X = F.build_pet_features(pets_n, svd=self.svd, include_svd=True)[
            F.STALL_FEATURES
        ]
        p_stall = self.stall.predict_proba(X)[:, 1]
        self._record("stall_model", (time.perf_counter() - t0) * 1000)
        return {"features": X, "p_stall": p_stall, "pets": pets_n}

    @staticmethod
    def medical_priority(pet_row: dict | pd.Series) -> tuple[float, list[str]]:
        """Composite 0-100 priority for the feed: stall probability + medical need + age."""
        p = float(pet_row.get("p_stall", 0.0))
        health = int(pet_row.get("Health", 1))
        age = float(pet_row.get("Age", 12))
        medical = {1: 0.0, 2: 0.55, 3: 1.0, 4: 0.2}.get(health, 0.0)
        age_c = float(np.clip(age / 120.0, 0.0, 1.0))
        score = 100.0 * float(
            np.clip(0.70 * p + 0.18 * medical + 0.12 * age_c, 0.0, 1.0)
        )
        reasons = []
        if p >= 0.45:
            reasons.append(
                f"{round(100 * p)}% predicted stall risk (overlooked after 30 days)"
            )
        elif p >= 0.28:
            reasons.append(f"{round(100 * p)}% stall risk — above the 25% average")
        if health == 3:
            reasons.append("Severe injury/illness: needs ongoing veterinary care")
        elif health == 2:
            reasons.append("Minor injury/illness: recovering and needs care")
        if age >= 85:
            reasons.append(
                f"Senior pet ({age // 12} years old) — slower adoption market"
            )
        elif age <= 3:
            reasons.append("Young kitten/puppy — high adoption demand")
        if int(pet_row.get("Vaccinated", 2)) != 1:
            reasons.append("Vaccination status not confirmed")
        if int(pet_row.get("Sterilized", 2)) != 1:
            reasons.append("Not yet sterilised")
        if int(pet_row.get("PhotoAmt", 0)) <= 2:
            reasons.append("Only 1-2 photos — low visibility")
        if float(pet_row.get("desc_quality_score", 50)) < 45:
            reasons.append("Thin listing description")
        if (
            int(pet_row.get("PhotoAmt", 0)) >= 5
            and int(pet_row.get("Vaccinated", 2)) == 1
            and health == 1
        ):
            reasons.append("Strong listing: healthy, vaccinated, 5+ photos")
        return round(score, 1), reasons[:4]

    # ------------------------------------------------------------ funding ML
    def _funding_probs(
        self,
        pet_features: pd.DataFrame,
        grid: np.ndarray,
        trust,
        duration,
        sponsor,
        photos,
        urgency,
    ) -> np.ndarray:
        """Vectorised P(fully funded) for one pet across a grid of goals."""
        n = len(grid)
        pet_rep = pet_features.iloc[[0] * n].reset_index(drop=True)
        Xc = F.build_funding_features(
            pet_rep,
            np.full(n, trust),
            grid,
            np.full(n, duration),
            np.full(n, sponsor),
            np.full(n, photos),
            np.full(n, urgency),
            include_svd=True,
        )
        return self.funding.predict_proba(Xc)[:, 1]

    def optimize_goal(
        self,
        p_stall_val: float,
        pet_features: pd.DataFrame,
        *,
        rescuer_trust: float,
        duration_days: float,
        sponsor_match: float,
        photos: float,
        min_prob: float = 0.55,
    ) -> dict:
        t0 = time.perf_counter()
        urgency = 100.0 * float(p_stall_val)
        P = self._funding_probs(
            pet_features,
            GOAL_GRID,
            rescuer_trust,
            duration_days,
            sponsor_match,
            photos,
            urgency,
        )
        exp = P * GOAL_GRID
        feasible = P >= min_prob
        if feasible.any():
            best = int(np.argmax(np.where(feasible, exp, -1.0)))
            constrained = True
        else:
            best = int(np.argmax(P))
            constrained = False
        self._record("funding_model", (time.perf_counter() - t0) * 1000)
        step = max(len(GOAL_GRID) // 40, 1)
        return {
            "goal_myr": float(GOAL_GRID[best]),
            "p_full": round(float(P[best]), 4),
            "expected_released_myr": round(float(exp[best]), 2),
            "constrained_by_min_prob": bool(constrained),
            "min_prob": float(min_prob),
            "curve": {
                "goal": [float(x) for x in GOAL_GRID[::step]],
                "p_full": [round(float(x), 4) for x in P[::step]],
                "expected_released": [round(float(x), 2) for x in exp[::step]],
            },
        }

    def probability_at_goal(
        self,
        p_stall_val: float,
        pet_features: pd.DataFrame,
        *,
        rescuer_trust: float,
        duration_days: float,
        sponsor_match: float,
        photos: float,
        goal_myr: float,
    ) -> dict:
        t0 = time.perf_counter()
        urgency = 100.0 * float(p_stall_val)
        Xc = F.build_funding_features(
            pet_features,
            [rescuer_trust],
            [goal_myr],
            [duration_days],
            [sponsor_match],
            [photos],
            [urgency],
            include_svd=True,
        )
        p = float(self.funding.predict_proba(Xc)[0, 1])
        self._record("funding_model", (time.perf_counter() - t0) * 1000)
        return {
            "goal_myr": float(goal_myr),
            "p_full": round(p, 4),
            "expected_released_myr": round(p * float(goal_myr), 2),
        }

    def score_campaign(
        self,
        pet: dict,
        *,
        requested_goal: float,
        duration_days: int,
        sponsor_match: float,
        rescuer_trust: float,
        min_prob: float = 0.55,
    ) -> dict:
        """Full Rescuer Studio analysis: urgency, goal, duration, descriptions, counterfactuals."""
        pet_n = F.normalize_pet_input(pd.DataFrame([pet]))
        sc = self.score_pets(pet_n)
        p_stall = float(sc["p_stall"][0])
        pet_features = sc["features"]
        photos = float(pet_n["PhotoAmt"].iloc[0])
        urgency_model = 100.0 * p_stall

        opt = self.optimize_goal(
            p_stall,
            pet_features,
            rescuer_trust=rescuer_trust,
            duration_days=duration_days,
            sponsor_match=sponsor_match,
            photos=photos,
            min_prob=min_prob,
        )
        at_request = self.probability_at_goal(
            p_stall,
            pet_features,
            rescuer_trust=rescuer_trust,
            duration_days=duration_days,
            sponsor_match=sponsor_match,
            photos=photos,
            goal_myr=requested_goal,
        )

        # recommended duration: best of common windows at the suggested goal
        dur_opts = [14, 21, 30, 45, 60]
        dur_results = []
        for d in dur_opts:
            r = self.probability_at_goal(
                p_stall,
                pet_features,
                rescuer_trust=rescuer_trust,
                duration_days=d,
                sponsor_match=sponsor_match,
                photos=photos,
                goal_myr=opt["goal_myr"],
            )
            dur_results.append(r)
        best_dur = max(dur_results, key=lambda r: r["expected_released_myr"])
        suggested_duration = int(duration_days) if duration_days in dur_opts else 30
        if best_dur["expected_released_myr"] >= opt["expected_released_myr"] * 1.05:
            suggested_duration = int(dur_opts[dur_results.index(best_dur)])
        # expected days to reach the goal (transparent heuristic derived from P_full)
        est_days = int(
            round(
                suggested_duration
                * float(np.clip(1.0 - 0.55 * opt["p_full"], 0.25, 0.95))
            )
        )
        est_days_request = int(
            round(
                duration_days
                * float(np.clip(1.0 - 0.55 * at_request["p_full"], 0.25, 0.95))
            )
        )

        # Counterfactual description / media suggestions
        priority_score, drivers = self.medical_priority(
            {
                **pet_n.iloc[0].to_dict(),
                "p_stall": p_stall,
                "desc_quality_score": float(
                    F.text_features([pet_n["Description"].iloc[0]])[
                        "desc_quality_score"
                    ].iloc[0]
                ),
            }
        )
        suggestions = []

        def _try(label: str, detail: str, pet_edit: dict | None = None, **ctx_edit):
            pet_try = pet_n.copy()
            if pet_edit:
                for k, v in pet_edit.items():
                    pet_try[k] = v
            tr = ctx_edit.get("rescuer_trust", rescuer_trust)
            du = ctx_edit.get("duration_days", duration_days)
            sp = ctx_edit.get("sponsor_match", sponsor_match)
            go = ctx_edit.get("goal_myr", requested_goal)
            ph = float(pet_try["PhotoAmt"].iloc[0])
            try_sc = self.score_pets(pet_try)
            r = self.probability_at_goal(
                float(try_sc["p_stall"][0]),
                try_sc["features"],
                rescuer_trust=tr,
                duration_days=du,
                sponsor_match=sp,
                photos=ph,
                goal_myr=go,
            )
            suggestions.append(
                {
                    "label": label,
                    "detail": detail,
                    "p_full_delta_pp": round(
                        100 * (r["p_full"] - at_request["p_full"]), 1
                    ),
                    "expected_released_delta_myr": round(
                        r["expected_released_myr"]
                        - at_request["expected_released_myr"],
                        2,
                    ),
                    "new_p_full": r["p_full"],
                }
            )

        desc = str(pet_n["Description"].iloc[0])
        if (
            len(desc) < 330
            or int(F.text_features([desc])["desc_char_len"].iloc[0]) < 330
        ):
            _try(
                "Enrich the description",
                "Add vaccination, temperament, litter/habit and contact details (~440 chars).",
                pet_edit={"Description": (desc.strip() + DESCRIPTION_UPGRADE).strip()},
            )
        if photos < 6:
            _try(
                "Add 4 more photos",
                "Listings with 6+ photos convert materially better in the funding model.",
                pet_edit={"PhotoAmt": min(photos + 4, 12)},
            )
        if int(pet_n["VideoAmt"].iloc[0]) == 0:
            _try(
                "Add a short video",
                "A 15-second clip lifts trust and click-through.",
                pet_edit={"VideoAmt": 1},
            )
        if sponsor_match < 1.0:
            _try(
                "Apply for 1:1 sponsor match",
                "Matched campaigns get a sponsored boost from the match pool.",
                sponsor_match=1.0,
            )
        if int(pet_n["Vaccinated"].iloc[0]) != 1:
            _try(
                "Confirm vaccination status",
                "Update the listing once vaccination records are available.",
                pet_edit={"Vaccinated": 1},
            )
        if duration_days < 45:
            _try(
                "Extend the window to 45 days",
                "More time compounds community sharing and sponsor matching.",
                duration_days=45,
            )
        suggestions = sorted(suggestions, key=lambda s: -s["p_full_delta_pp"])[:5]

        return {
            "p_stall": round(p_stall, 4),
            "stall_risk_pct": round(100 * p_stall, 1),
            "urgency_score": round(priority_score, 1),
            "urgency_model_input": round(urgency_model, 1),
            "priority_reasons": drivers,
            "description_quality": round(
                float(F.text_features([desc])["desc_quality_score"].iloc[0]), 1
            ),
            "suggested_goal_myr": opt["goal_myr"],
            "suggested_duration_days": suggested_duration,
            "suggested_p_full": opt["p_full"],
            "expected_released_myr": opt["expected_released_myr"],
            "expected_days_to_goal": est_days,
            "min_prob": min_prob,
            "curve": opt["curve"],
            "requested": {**at_request, "expected_days_to_goal": est_days_request},
            "suggestions": suggestions,
            "optimizer": opt,
        }

    # -------------------------------------------------------------- donor ML
    def score_donors(self, donors: pd.DataFrame, campaigns: pd.DataFrame) -> dict:
        """Score donor x campaign pairs: P(donate), expected gift and personalised ask."""
        t0 = time.perf_counter()
        X = F.build_donor_features(donors, campaigns)
        p = self.donor.predict_proba(X)[:, 1]
        amount = np.expm1(np.clip(self.donor_amount.predict(X), 0, np.log1p(600)))
        self._record("donor_model", (time.perf_counter() - t0) * 1000)
        ask = ASK_TIERS[np.abs(amount[:, None] - ASK_TIERS[None, :]).argmin(axis=1)]
        return {
            "p_donate": p,
            "expected_gift_myr": np.round(p * amount, 2),
            "predicted_amount_myr": np.round(amount, 2),
            "recommended_ask_myr": ask,
        }

    # -------------------------------------------------------------- fraud ML
    @staticmethod
    def _fraud_feature_dict(application: dict) -> dict:
        f = dict(F.FRAUD_DEFAULTS)
        for k in F.FRAUD_DEFAULTS:
            if k in application and application[k] is not None:
                try:
                    f[k] = float(application[k])
                except (TypeError, ValueError):
                    f[k] = F.FRAUD_DEFAULTS[k]
        if "is_cat" not in application and "species" in application:
            f["is_cat"] = (
                1.0
                if str(application.get("species", "cat")).lower()
                in ("cat", "2", "kucing")
                else 0.0
            )
        # clip to training support to avoid extrapolation attacks
        f["account_age_days"] = float(np.clip(f["account_age_days"], 0, 3000))
        f["goal_myr"] = float(np.clip(f["goal_myr"], 0, 20000))
        for k in [
            "campaigns_last_30d",
            "photo_count",
            "donor_velocity_1h",
            "prior_flags",
        ]:
            f[k] = float(np.clip(f[k], 0, 100))
        for k in [
            "photo_reuse_sim",
            "desc_reuse_sim",
            "unique_ip_ratio",
            "identity_mismatch",
            "urgency_words",
        ]:
            f[k] = float(np.clip(f[k], 0.0, 1.0))
        for k in ["phone_verified", "id_verified", "contact_plausible"]:
            f[k] = 1.0 if f[k] >= 0.5 else 0.0
        return f

    def score_fraud_batch(self, applications: list[dict]) -> list[dict]:
        """Vectorised fraud scoring for one or many applications."""
        t0 = time.perf_counter()
        if not applications:
            return []
        cleaned = [self._fraud_feature_dict(a) for a in applications]
        X = pd.DataFrame(
            [[f[c] for c in F.FRAUD_FEATURES] for f in cleaned],
            columns=F.FRAUD_FEATURES,
        )
        p_sup_all = self.fraud.predict_proba(X)[:, 1]
        anom_all = -self.fraud_iforest.score_samples(X)
        ref = self.fraud_thresholds["anomaly_ref"]
        anom_pct_all = np.searchsorted(ref, anom_all) / max(len(ref), 1)
        try:
            contrib_all = self.fraud.models[-1].booster_.predict(X, pred_contrib=True)[
                :, :-1
            ]
        except Exception:  # pragma: no cover - explanation must never break scoring
            contrib_all = None
        block_thr = float(self.fraud_thresholds["block_threshold"])
        review_thr = float(self.fraud_thresholds["review_threshold"])
        out = []
        for idx, f in enumerate(cleaned):
            p_sup = float(p_sup_all[idx])
            anom_pct = float(anom_pct_all[idx])
            hybrid = 0.9 * p_sup + 0.1 * anom_pct
            tier = (
                "block"
                if hybrid >= block_thr
                else ("review" if hybrid >= review_thr else "allow")
            )
            triggered = [label for label, rule in F.FRAUD_RULES if rule(f)]
            contributions = []
            if contrib_all is not None:
                contrib = contrib_all[idx]
                for i in np.argsort(contrib)[::-1]:
                    if contrib[i] > 0.05:
                        feat_name = F.FRAUD_FEATURES[i]
                        label = FRAUD_FEATURE_LABELS.get(feat_name, feat_name)
                        if feat_name == "photo_count" and f["photo_count"] > 0:
                            label = "photo count"
                        elif (
                            feat_name == "account_age_days"
                            and f["account_age_days"] >= 60
                        ):
                            label = "account age"
                        elif (
                            feat_name == "bank_change_days"
                            and f["bank_change_days"] >= 60
                        ):
                            label = "bank-account age"
                        contributions.append(
                            f"ML signal: {label} (value {f[feat_name]:g}, +{contrib[i]:.2f} log-odds)"
                        )
            reasons = triggered + contributions
            if not triggered and contributions:
                reasons = [
                    "No rule-based red flags triggered. Risk is low."
                ] + contributions
            out.append(
                {
                    "risk_score": round(100.0 * hybrid, 1),
                    "risk_probability": round(hybrid, 4),
                    "supervised_probability": round(p_sup, 4),
                    "anomaly_percentile": round(anom_pct, 3),
                    "tier": tier,
                    "decision": {
                        "allow": "ALLOW",
                        "review": "MANUAL REVIEW",
                        "block": "BLOCK & ESCALATE",
                    }[tier],
                    "reasons": reasons[:6]
                    or [
                        "No fraud signals triggered — consistent with verified rescuers."
                    ],
                    "rule_hits": triggered,
                    "features_used": {k: round(float(v), 4) for k, v in f.items()},
                    "thresholds": {
                        "block": round(block_thr, 4),
                        "review": round(review_thr, 4),
                    },
                    "rule_pass": {
                        lbl: (lbl not in triggered) for lbl, _ in F.FRAUD_RULES
                    },
                }
            )
        self._record("fraud_model", (time.perf_counter() - t0) * 1000)
        return out

    def score_fraud(self, application: dict) -> dict:
        return self.score_fraud_batch([application])[0]

    # ------------------------------------------------------------ benchmarks
    def benchmark_latency(self, n: int = 30) -> dict:
        """Tiny self-benchmark used by the economics panel (not persisted)."""
        pets = pd.read_csv(ROOT / "data" / "pets.csv").head(n).copy()
        t0 = time.perf_counter()
        _ = self.score_pets(pets)
        stall_ms = (time.perf_counter() - t0) * 1000 / n

        pet1 = pets.head(1)
        t0 = time.perf_counter()
        sc = self.score_pets(pet1)
        _ = self._funding_probs(
            sc["features"], GOAL_GRID, 0.6, 30, 1.0, 4, float(100 * sc["p_stall"][0])
        )
        funding_ms = (time.perf_counter() - t0) * 1000

        t0 = time.perf_counter()
        _ = self.score_fraud({"account_age_days": 200, "goal_myr": 500})
        fraud_ms = (time.perf_counter() - t0) * 1000
        return {
            "stall_ms_per_pet": round(stall_ms, 3),
            "funding_optimizer_ms": round(funding_ms, 2),
            "fraud_ms": round(fraud_ms, 2),
            "n": n,
        }

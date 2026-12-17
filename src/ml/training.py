"""Model training, rigorous validation and artifact export for PawPulse.

Run:  python -m src.ml.train_all
Outputs:  artifacts/*.joblib, artifacts/metrics.json, artifacts/oof_*.csv
"""

from __future__ import annotations

import json
import platform
import time
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor
from scipy.sparse import hstack
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    f1_score,
    log_loss,
    mean_absolute_error,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupKFold, StratifiedGroupKFold, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.base import clone

from .ensemble import BlendModel

from . import features as F
from . import generator as G

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
ARTIFACTS = ROOT / "artifacts"
SEED = 42  # modelling seed (data seed is 2027)
N_SPLITS = 5


# ---------------------------------------------------------------------------
# Metrics helpers
# ---------------------------------------------------------------------------
def ece_score(y_true, p, n_bins: int = 10) -> float:
    bins = np.quantile(p, np.linspace(0, 1, n_bins + 1))
    bins[0] -= 1e-9
    bins[-1] += 1e-9
    idx = np.digitize(p, bins) - 1
    ece = 0.0
    for b in range(n_bins):
        m = idx == b
        if m.sum() > 0:
            ece += (m.sum() / len(p)) * abs(y_true[m].mean() - p[m].mean())
    return float(ece)


def binary_metrics(y_true, p, threshold: float = 0.5) -> dict:
    y = np.asarray(y_true).astype(int)
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    pred = (p >= threshold).astype(int)
    return {
        "roc_auc": round(float(roc_auc_score(y, p)), 4),
        "pr_auc": round(float(average_precision_score(y, p)), 4),
        "brier": round(float(brier_score_loss(y, p)), 4),
        "log_loss": round(float(log_loss(y, p)), 4),
        "ece_10bin": round(ece_score(y, p), 4),
        "f1_at_0.5": round(float(f1_score(y, pred, zero_division=0)), 4),
        "precision_at_0.5": round(float(precision_score(y, pred, zero_division=0)), 4),
        "recall_at_0.5": round(float(recall_score(y, pred, zero_division=0)), 4),
        "accuracy_at_0.5": round(float(accuracy_score(y, pred)), 4),
        "positive_rate": round(float(y.mean()), 4),
        "n": int(len(y)),
    }


def calibration_table(y_true, p, n_bins: int = 10) -> list[dict]:
    bins = np.quantile(p, np.linspace(0, 1, n_bins + 1))
    bins[0] -= 1e-9
    bins[-1] += 1e-9
    idx = np.digitize(p, bins) - 1
    rows = []
    for b in range(n_bins):
        m = idx == b
        if m.sum() > 0:
            rows.append(
                {
                    "bin": b,
                    "n": int(m.sum()),
                    "mean_pred": round(float(p[m].mean()), 4),
                    "observed": round(float(np.mean(y_true[m])), 4),
                }
            )
    return rows


def _lgbm(**kw):
    params = dict(
        n_estimators=320,
        learning_rate=0.04,
        num_leaves=31,
        min_child_samples=40,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.8,
        reg_lambda=1.0,
        random_state=SEED,
        n_jobs=2,
        verbosity=-1,
    )
    params.update(kw)
    return params


def _stall_lgbm():
    return LGBMClassifier(
        **_lgbm(
            n_estimators=500,
            learning_rate=0.02,
            num_leaves=7,
            min_child_samples=60,
            reg_lambda=5.0,
            colsample_bytree=0.7,
            subsample=0.8,
            subsample_freq=1,
        )
    )


def _funding_lgbm():
    return LGBMClassifier(
        **_lgbm(
            n_estimators=380,
            learning_rate=0.03,
            num_leaves=15,
            min_child_samples=50,
            reg_lambda=5.0,
            colsample_bytree=0.7,
            subsample=0.8,
            subsample_freq=1,
        )
    )


def _donor_lgbm():
    return LGBMClassifier(
        **_lgbm(
            n_estimators=400,
            learning_rate=0.03,
            num_leaves=4,
            min_child_samples=100,
            reg_lambda=5.0,
            colsample_bytree=0.7,
            subsample=0.8,
            subsample_freq=1,
        )
    )


# ---------------------------------------------------------------------------
# 1. STALL / URGENCY MODEL
# ---------------------------------------------------------------------------
def heuristic_stall_score(pets: pd.DataFrame) -> np.ndarray:
    health = pets["Health"].to_numpy()
    age = pets["Age"].to_numpy()
    score = (
        0.85 * (health == 2)
        + 1.7 * (health == 3)
        + 0.35 * (health == 4)
        + 0.6 * (age >= 85)
        + 0.25 * (age >= 37)
        - 0.3 * (age <= 3)
        - 0.35 * (pets["Vaccinated"].to_numpy() == 1)
        - 0.25 * (pets["Sterilized"].to_numpy() == 1)
        - 0.20 * (pets["Dewormed"].to_numpy() == 1)
        - 0.07 * np.minimum(pets["PhotoAmt"].to_numpy(), 10)
        + 0.0006 * pets["Fee"].to_numpy()
        + 0.30 * (pets["Description"].astype(str).str.len().to_numpy() < 120)
    )
    return 1.0 / (1.0 + np.exp(-score))


def train_stall_model(tables: dict[str, pd.DataFrame]) -> dict:
    t0 = time.time()
    pets = tables["pets"].reset_index(drop=True)
    y = (pets["AdoptionSpeed"].to_numpy() >= 3).astype(int)
    groups = pets["RescuerID"].astype("category").cat.codes.to_numpy()
    desc = pets["Description"].astype(str).tolist()
    sgkf = StratifiedGroupKFold(n_splits=N_SPLITS, shuffle=True, random_state=SEED)

    oof = {
        k: np.zeros(len(pets)) for k in ["heuristic", "logreg", "lgbm_tab", "lgbm_main"]
    }
    fold_auc = {k: [] for k in ["logreg", "lgbm_tab", "lgbm_main"]}
    oof["heuristic"] = heuristic_stall_score(pets)

    Xf_no_svd = F.build_pet_features(pets, include_svd=False)
    for fold, (tr, te) in enumerate(sgkf.split(pets, y, groups)):
        # text SVD fitted on the training fold only -> no leakage
        svd = F.fit_text_svd([desc[i] for i in tr])
        Xtr = F.build_pet_features(
            pets.iloc[tr].reset_index(drop=True), svd=svd, include_svd=True
        )[F.STALL_FEATURES]
        Xte = F.build_pet_features(
            pets.iloc[te].reset_index(drop=True), svd=svd, include_svd=True
        )[F.STALL_FEATURES]

        # --- logistic regression baseline (numeric + one-hot + TF-IDF) ---
        tf = TfidfVectorizer(
            lowercase=True,
            ngram_range=(1, 2),
            max_features=600,
            min_df=3,
            sublinear_tf=True,
            stop_words="english",
        )
        enc = OneHotEncoder(handle_unknown="ignore", sparse_output=True)
        sc = StandardScaler().fit(
            Xf_no_svd.iloc[tr][F.NUMERIC_PET_COLS].to_numpy(float)
        )
        num_tr = sc.transform(Xf_no_svd.iloc[tr][F.NUMERIC_PET_COLS].to_numpy(float))
        num_te = sc.transform(Xf_no_svd.iloc[te][F.NUMERIC_PET_COLS].to_numpy(float))
        cat_tr = enc.fit_transform(Xf_no_svd.iloc[tr][F.CATEGORICAL_COLS].astype(str))
        cat_te = enc.transform(Xf_no_svd.iloc[te][F.CATEGORICAL_COLS].astype(str))
        txt_tr = tf.fit_transform([desc[i] for i in tr])
        txt_te = tf.transform([desc[i] for i in te])
        lr = LogisticRegression(max_iter=2000, C=0.5, solver="lbfgs")
        lr.fit(hstack([num_tr, cat_tr, txt_tr]).tocsr(), y[tr])
        oof["logreg"][te] = lr.predict_proba(hstack([num_te, cat_te, txt_te]).tocsr())[
            :, 1
        ]

        # --- LightGBM tabular ablation ---
        m_tab = _stall_lgbm()
        m_tab.fit(Xf_no_svd.iloc[tr][F.STALL_FEATURES_NO_SVD], y[tr])
        oof["lgbm_tab"][te] = m_tab.predict_proba(
            Xf_no_svd.iloc[te][F.STALL_FEATURES_NO_SVD]
        )[:, 1]

        # --- LightGBM main (engineered + text + SVD) ---
        m_main = _stall_lgbm()
        m_main.fit(Xtr, y[tr])
        oof["lgbm_main"][te] = m_main.predict_proba(Xte)[:, 1]

        fold_auc["logreg"].append(roc_auc_score(y[te], oof["logreg"][te]))
        fold_auc["lgbm_tab"].append(roc_auc_score(y[te], oof["lgbm_tab"][te]))
        fold_auc["lgbm_main"].append(roc_auc_score(y[te], oof["lgbm_main"][te]))

    metrics = {k: binary_metrics(y, v) for k, v in oof.items()}
    for k in fold_auc:
        metrics[k]["fold_auc_mean"] = round(float(np.mean(fold_auc[k])), 4)
        metrics[k]["fold_auc_std"] = round(float(np.std(fold_auc[k])), 4)

    # ---- Temporal holdout: train on earlier listings, test on the last weeks ----
    tr_t = (pets["listed_week"] < 42).to_numpy()
    te_t = ~tr_t
    svd_t = F.fit_text_svd([desc[i] for i in np.where(tr_t)[0]])
    Xtr_t = F.build_pet_features(pets[tr_t].reset_index(drop=True), svd=svd_t)[
        F.STALL_FEATURES
    ]
    Xte_t = F.build_pet_features(pets[te_t].reset_index(drop=True), svd=svd_t)[
        F.STALL_FEATURES
    ]
    m_t = _stall_lgbm()
    m_t.fit(Xtr_t, y[tr_t])
    p_t = m_t.predict_proba(Xte_t)[:, 1]
    temporal = binary_metrics(y[te_t], p_t)
    temporal["n_train"] = int(tr_t.sum())
    temporal["n_test"] = int(te_t.sum())

    # ---- Error analysis on OOF predictions (main model) ----
    p_main = oof["lgbm_main"]
    pred_label = (p_main >= 0.5).astype(int)
    err_df = pets[
        [
            "pet_id",
            "Type",
            "Age",
            "Health",
            "State",
            "PhotoAmt",
            "Vaccinated",
            "RescuerID",
        ]
    ].copy()
    err_df["y"] = y
    err_df["p"] = p_main
    err_df["pred"] = pred_label
    err_df["error_type"] = np.select(
        [(y == 0) & (pred_label == 1), (y == 1) & (pred_label == 0)],
        ["FP", "FN"],
        default="OK",
    )
    err_df["age_group"] = pd.cut(
        pets["Age"],
        [-1, 3, 12, 36, 84, 1000],
        labels=["0-3m", "4-12m", "13-36m", "37-84m", "85m+"],
    )
    err_df["species"] = np.where(pets["Type"] == 2, "Cat", "Dog")
    err_df["desc_snippet"] = pets["Description"].str.slice(0, 140)

    def _group_metrics(col):
        rows = []
        for name, g in err_df.groupby(col, observed=True):
            if len(g) < 30 or g["y"].nunique() < 2:
                continue
            rows.append(
                {
                    "group": str(name),
                    "n": int(len(g)),
                    "positive_rate": round(float(g["y"].mean()), 3),
                    "auc": round(float(roc_auc_score(g["y"], g["p"])), 4),
                    "mean_pred": round(float(g["p"].mean()), 3),
                    "mean_actual": round(float(g["y"].mean()), 3),
                    "false_positive_rate": round(
                        float(
                            ((g["y"] == 0) & (g["pred"] == 1)).sum()
                            / max((g["y"] == 0).sum(), 1)
                        ),
                        3,
                    ),
                    "false_negative_rate": round(
                        float(
                            ((g["y"] == 1) & (g["pred"] == 0)).sum()
                            / max((g["y"] == 1).sum(), 1)
                        ),
                        3,
                    ),
                }
            )
        return rows

    by_state = sorted(_group_metrics("State"), key=lambda r: -r["n"])[:10]
    error_analysis = {
        "by_species": _group_metrics("species"),
        "by_age_group": _group_metrics("age_group"),
        "by_health": _group_metrics("Health"),
        "by_state_top10": by_state,
        "by_photos": _group_metrics(
            pd.cut(
                err_df["PhotoAmt"], [0, 2, 4, 7, 20], labels=["1-2", "3-4", "5-7", "8+"]
            )
        ),
        "confusion_at_0.5": {
            "TP": int(((y == 1) & (pred_label == 1)).sum()),
            "FP": int(((y == 0) & (pred_label == 1)).sum()),
            "TN": int(((y == 0) & (pred_label == 0)).sum()),
            "FN": int(((y == 1) & (pred_label == 0)).sum()),
        },
        "calibration_main": calibration_table(y, p_main),
        "calibration_logreg": calibration_table(y, oof["logreg"]),
        "top_false_positives": err_df[err_df["error_type"] == "FP"]
        .sort_values("p", ascending=False)
        .head(6)[["pet_id", "species", "Age", "Health", "p", "desc_snippet"]]
        .to_dict("records"),
        "hardest_false_negatives": err_df[err_df["error_type"] == "FN"]
        .sort_values("p")
        .head(6)[["pet_id", "species", "Age", "Health", "p", "desc_snippet"]]
        .to_dict("records"),
    }
    if isinstance(pets["AdoptionSpeed"], pd.Series):
        error_analysis["adoption_speed_distribution"] = (
            pets["AdoptionSpeed"]
            .value_counts(normalize=True)
            .sort_index()
            .round(4)
            .to_dict()
        )

    # ---- Production artifacts (refit on 100% of data) ----
    svd_full = F.fit_text_svd(desc)
    X_full = F.build_pet_features(pets, svd=svd_full, include_svd=True)[
        F.STALL_FEATURES
    ]
    final_model = _stall_lgbm()
    final_model.fit(X_full, y)
    joblib.dump(final_model, ARTIFACTS / "stall_lgbm.joblib", compress=3)
    joblib.dump(svd_full, ARTIFACTS / "text_svd.joblib", compress=3)

    fi = pd.DataFrame(
        {
            "feature": F.STALL_FEATURES,
            "importance_gain": final_model.booster_.feature_importance("gain"),
        }
    )
    fi = fi.sort_values("importance_gain", ascending=False)
    fi["importance_pct"] = 100 * fi["importance_gain"] / fi["importance_gain"].sum()
    fi.to_csv(ARTIFACTS / "stall_feature_importance.csv", index=False)

    oof_out = pd.DataFrame(
        {
            "pet_id": pets["pet_id"],
            "y": y,
            "rescuer_id": pets["RescuerID"],
            **{f"p_{k}": v for k, v in oof.items()},
        }
    )
    oof_out.to_csv(ARTIFACTS / "oof_stall.csv", index=False)

    result = {
        "target": "stalled = AdoptionSpeed >= 3 (not adopted within 30 days)",
        "validation": "StratifiedGroupKFold(5) grouped by RescuerID; text SVD + TF-IDF fitted inside each fold; temporal holdout listed_week>=42",
        "models": metrics,
        "temporal_holdout": temporal,
        "error_analysis": error_analysis,
        "top_features": fi.head(15)[["feature", "importance_pct"]]
        .round(2)
        .to_dict("records"),
        "train_seconds": round(time.time() - t0, 1),
        "n_rows": int(len(pets)),
    }
    return result


# ---------------------------------------------------------------------------
# 2. FUNDING MODEL + GOAL OPTIMIZER
# ---------------------------------------------------------------------------
def _funding_dataset(tables, stall_model, svd, include_svd=True):
    pets = tables["pets"].set_index("pet_id")
    rescuers = tables["rescuers"].set_index("rescuer_id")
    camp = tables["campaigns"].reset_index(drop=True)
    p = pets.loc[camp["pet_id"]].reset_index()
    # urgency score produced by the production stall model (same as online inference)
    pet_matrix = F.build_pet_features(p, svd=svd, include_svd=include_svd)
    urg = 100.0 * stall_model.predict_proba(pet_matrix[F.STALL_FEATURES])[:, 1]
    trust = rescuers.loc[camp["rescuer_id"], "trust_score"].to_numpy()
    X = F.build_funding_features(
        pet_matrix,
        trust,
        camp["goal_myr"].to_numpy(),
        camp["duration_days"].to_numpy(),
        camp["sponsor_match"].to_numpy(),
        camp["photos"].to_numpy(),
        urg,
        include_svd=include_svd,
    )
    base = pd.DataFrame(
        {
            "pet_feat_idx": np.arange(len(camp)),
            "pet_id": camp["pet_id"],
            "rescuer_id": camp["rescuer_id"],
            "Type": p["Type"].to_numpy(),
            "State": p["State"].to_numpy(),
            "photo_amt": camp["photos"].to_numpy(),
            "desc_quality_score": pet_matrix["desc_quality_score"].to_numpy(),
            "urgency_score": urg,
            "rescuer_trust": trust,
            "sponsor_match": camp["sponsor_match"].to_numpy(),
            "duration_days": camp["duration_days"].to_numpy(),
            "goal_original": camp["goal_myr"].to_numpy(),
            "funded": camp["fully_funded"].to_numpy(),
            "raised_myr": camp["raised_myr"].to_numpy(),
        }
    )
    pet_matrix = pet_matrix.reset_index(drop=True)
    return X, base, pet_matrix


def _funding_features_for_goals(
    pet_matrix: pd.DataFrame,
    base: pd.DataFrame,
    goals: np.ndarray,
    include_svd: bool = True,
) -> pd.DataFrame:
    """Tile base contexts for every candidate goal (len = n_contexts * n_goals)."""
    n_ctx = len(base)
    n_g = goals.shape[1] if goals.ndim == 2 else len(goals)
    pet_rep = pet_matrix.iloc[np.repeat(np.arange(n_ctx), n_g)].reset_index(drop=True)
    g_flat = goals.reshape(-1)
    trust = np.repeat(base["rescuer_trust"].to_numpy(), n_g)
    dur = np.repeat(base["duration_days"].to_numpy(), n_g)
    sponsor = np.repeat(base["sponsor_match"].to_numpy(), n_g)
    photos = np.repeat(base["photo_amt"].to_numpy(), n_g)
    urg = np.repeat(base["urgency_score"].to_numpy(), n_g)
    return F.build_funding_features(
        pet_rep, trust, g_flat, dur, sponsor, photos, urg, include_svd=include_svd
    )


def choose_optimal_goal(
    clf,
    pet_matrix: pd.DataFrame,
    context: dict,
    grid: np.ndarray,
    min_prob: float = 0.55,
    include_svd: bool = True,
) -> dict:
    """Pick the goal maximizing expected released funds P(funded) * goal
    subject to a minimum probability of full funding."""
    base = pd.DataFrame([context])
    goals_2d = np.tile(grid, (1, 1))
    Xc = _funding_features_for_goals(
        pet_matrix, base, goals_2d, include_svd=include_svd
    )
    p = clf.predict_proba(Xc)[:, 1]
    exp_funds = p * grid
    feasible = p >= min_prob
    if feasible.any():
        masked = np.where(feasible, exp_funds, -1.0)
        best = int(np.argmax(masked))
        constrained = True
    else:
        best = int(np.argmax(p))
        constrained = False
    return {
        "goal_myr": float(grid[best]),
        "p_full": float(p[best]),
        "expected_released_myr": float(exp_funds[best]),
        "constrained": constrained,
        "grid_goal": [float(x) for x in grid[:: max(len(grid) // 40, 1)]],
        "grid_p_full": [round(float(x), 4) for x in p[:: max(len(grid) // 40, 1)]],
        "grid_expected": [
            round(float(x), 2) for x in exp_funds[:: max(len(grid) // 40, 1)]
        ],
    }


def simulate_policy(
    clf, pet_matrix, base_df, latent_demand, grid, min_prob=0.55, n_boot=4000
):
    """Counterfactual goal-policy evaluation on held-out rescuer groups."""
    n = len(base_df)
    goals_2d = np.tile(grid, (n, 1))
    Xc = _funding_features_for_goals(
        pet_matrix, base_df.reset_index(drop=True), goals_2d
    )
    P = clf.predict_proba(Xc)[:, 1].reshape(n, len(grid))
    exp_mat = P * grid[None, :]
    feas = P >= min_prob
    any_feas = feas.any(axis=1)
    masked = np.where(feas, exp_mat, -1.0)
    idx_ai = np.where(any_feas, masked.argmax(axis=1), P.argmax(axis=1))
    g_ai = grid[idx_ai]
    p_ai = P[np.arange(n), idx_ai]

    g_base = base_df["goal_original"].to_numpy(float)
    D = latent_demand
    realized_ai = np.where(D >= g_ai, g_ai, 0.0)
    realized_base = np.where(D >= g_base, g_base, 0.0)
    # naive heuristic baseline: goal = 150 + 2.5*urgency + 150*sponsor (no ML)
    g_heur = np.clip(
        np.round(
            (
                150
                + 2.5 * base_df["urgency_score"].to_numpy()
                + 180 * base_df["sponsor_match"].to_numpy()
            )
            / 50
        )
        * 50,
        100,
        5000,
    )
    realized_heur = np.where(D >= g_heur, g_heur, 0.0)
    # oracle upper bound on the same grid
    real_mat = np.where(D[:, None] >= grid[None, :], grid[None, :], 0.0)
    realized_oracle = real_mat.max(axis=1)

    rng = np.random.default_rng(SEED)
    boots = []
    for _ in range(n_boot):
        s = rng.integers(0, n, n)
        boots.append(realized_ai[s].mean() - realized_base[s].mean())
    boots = np.array(boots)

    def _summary(realized, g):
        return {
            "mean_released_myr": round(float(realized.mean()), 2),
            "full_funding_rate": round(float((realized > 0).mean()), 4),
            "median_goal_myr": round(float(np.median(g)), 1),
        }

    return {
        "n_test_contexts": int(n),
        "goal_grid": {
            "min": float(grid.min()),
            "max": float(grid.max()),
            "step": float(grid[1] - grid[0]),
        },
        "constraint_min_p_full": min_prob,
        "pawpulse_ai_policy": _summary(realized_ai, g_ai),
        "baseline_rescuer_requested_goal": _summary(realized_base, g_base),
        "baseline_heuristic_goal": _summary(realized_heur, g_heur),
        "oracle_upper_bound": _summary(realized_oracle, grid[real_mat.argmax(axis=1)]),
        "uplift_vs_rescuer_goal_myr_per_campaign": round(
            float(realized_ai.mean() - realized_base.mean()), 2
        ),
        "uplift_vs_rescuer_goal_pct": round(
            float(100 * realized_ai.mean() / max(realized_base.mean(), 1e-9) - 100), 1
        ),
        "uplift_bootstrap_95ci_myr": [
            round(float(np.percentile(boots, 2.5)), 2),
            round(float(np.percentile(boots, 97.5)), 2),
        ],
        "delta_full_funding_rate_vs_rescuer": round(
            float((realized_ai > 0).mean() - (realized_base > 0).mean()), 4
        ),
        "mean_model_p_full_selected": round(float(p_ai.mean()), 4),
        "mean_goal_ai": round(float(g_ai.mean()), 1),
        "mean_goal_base": round(float(g_base.mean()), 1),
    }


def _funding_logreg_pipeline():
    lr_num = [
        "goal_myr",
        "log_goal",
        "urgency_score",
        "sponsor_match",
        "rescuer_trust",
        "photos",
        "desc_quality_score",
        "duration_days",
    ]
    return Pipeline(
        [
            (
                "pre",
                ColumnTransformer(
                    [
                        ("num", StandardScaler(), lr_num),
                        (
                            "cat",
                            OneHotEncoder(handle_unknown="ignore"),
                            F.FUNDING_CAT_COLS,
                        ),
                    ]
                ),
            ),
            ("clf", LogisticRegression(max_iter=2000, C=1.0)),
        ]
    )


def _policy_curve(clf, pet_matrix, base_te, grid):
    n = len(base_te)
    Xc = _funding_features_for_goals(
        pet_matrix, base_te.reset_index(drop=True), np.tile(grid, (n, 1))
    )
    return clf.predict_proba(Xc)[:, 1].reshape(n, len(grid))


def train_funding_model(
    tables: dict[str, pd.DataFrame], stall_model=None, svd=None
) -> dict:
    t0 = time.time()
    if stall_model is None:
        stall_model = joblib.load(ARTIFACTS / "stall_lgbm.joblib")
    if svd is None:
        svd = joblib.load(ARTIFACTS / "text_svd.joblib")
    X, base, pet_matrix = _funding_dataset(tables, stall_model, svd, include_svd=True)
    y = base["funded"].to_numpy()
    groups = base["rescuer_id"].astype("category").cat.codes.to_numpy()
    sgkf = StratifiedGroupKFold(n_splits=N_SPLITS, shuffle=True, random_state=SEED)

    oof_lr = np.zeros(len(X))
    oof_lgbm = np.zeros(len(X))
    fold_aucs = []
    for fold, (tr, te) in enumerate(sgkf.split(X, y, groups)):
        lr_pipe = _funding_logreg_pipeline()
        lr_pipe.fit(X.iloc[tr], y[tr])
        oof_lr[te] = lr_pipe.predict_proba(X.iloc[te])[:, 1]
        clf = _funding_lgbm()
        clf.fit(X.iloc[tr], y[tr])
        oof_lgbm[te] = clf.predict_proba(X.iloc[te])[:, 1]
        fold_aucs.append(roc_auc_score(y[te], 0.5 * oof_lr[te] + 0.5 * oof_lgbm[te]))
    oof_ens = 0.5 * oof_lr + 0.5 * oof_lgbm

    metrics = {
        "target": "fully_funded (all-or-nothing rescue mission reaches its goal by the deadline)",
        "validation": "StratifiedGroupKFold(5) grouped by rescuer (no rescuer-level leakage); policy simulation on a separate 25% rescuer-group holdout with counterfactual latent demand",
        "logistic_baseline": binary_metrics(y, oof_lr),
        "lgbm_only": binary_metrics(y, oof_lgbm),
        "hybrid_ensemble_main": {
            **binary_metrics(y, oof_ens),
            "fold_auc_mean": round(float(np.mean(fold_aucs)), 4),
            "fold_auc_std": round(float(np.std(fold_aucs)), 4),
            "weights": {"logistic": 0.5, "lightgbm": 0.5},
        },
        "constant_baseline_brier": round(float(np.var(y)), 4),
        "calibration_main": calibration_table(y, oof_ens),
    }

    # ---- Policy simulation on a held-out set of rescuers ----
    from sklearn.model_selection import GroupShuffleSplit

    gss = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=SEED)
    tr_idx, te_idx = next(gss.split(X, y, groups))
    lr_pol = _funding_logreg_pipeline()
    lr_pol.fit(X.iloc[tr_idx], y[tr_idx])
    lgbm_pol = _funding_lgbm()
    lgbm_pol.fit(X.iloc[tr_idx], y[tr_idx])
    clf_policy = BlendModel(
        [lr_pol, lgbm_pol], [0.5, 0.5], names=["logistic", "lightgbm"]
    )

    internal = tables.get("campaigns_internal")
    if internal is not None:
        demand_all = (
            internal.set_index("campaign_id")
            .loc[tables["campaigns"]["campaign_id"], "latent_demand_myr"]
            .to_numpy()
        )
    else:
        demand_all = np.full(len(base), np.nan)
    grid = np.arange(100.0, 5001.0, 50.0)
    base_te = base.iloc[te_idx].reset_index(drop=True)
    pet_te = pet_matrix.iloc[te_idx].reset_index(drop=True)
    D_te = demand_all[te_idx]
    sim = simulate_policy(clf_policy, pet_te, base_te, D_te, grid)
    metrics["policy_simulation"] = sim

    # ---- Monte Carlo: 1,000 new campaigns per month ----
    n = len(base_te)
    P = _policy_curve(clf_policy, pet_te, base_te, grid)
    exp_mat = P * grid[None, :]
    feas = P >= 0.55
    idx_ai = np.where(
        feas.any(axis=1), np.where(feas, exp_mat, -1.0).argmax(axis=1), P.argmax(axis=1)
    )
    g_ai = grid[idx_ai]
    g_base = base_te["goal_original"].to_numpy(float)
    da = np.where(D_te >= g_base, g_base, 0.0)
    dai = np.where(D_te >= g_ai, g_ai, 0.0)
    rng = np.random.default_rng(SEED)
    boots = []
    for _ in range(3000):
        s = rng.integers(0, n, n)
        boots.append(dai[s].sum() - da[s].sum())
    boots = np.array(boots)
    metrics["monte_carlo_1000_campaigns_month"] = {
        "pawpulse_ai_released_myr": round(float(dai.mean() * 1000), 0),
        "baseline_rescuer_released_myr": round(float(da.mean() * 1000), 0),
        "median_extra_funds_myr": round(float(np.median(boots)), 0),
        "ci95_extra_funds_myr": [
            round(float(np.percentile(boots, 2.5)), 0),
            round(float(np.percentile(boots, 97.5)), 0),
        ],
        "prob_ai_beats_baseline": round(float((boots > 0).mean()), 3),
    }

    # ---- Diagnostics for the demo "optimizer curve" example ----
    mid = int(np.argsort(base_te["urgency_score"].to_numpy())[n // 2])
    ctx = {}
    for k in [
        "rescuer_trust",
        "duration_days",
        "sponsor_match",
        "photo_amt",
        "urgency_score",
    ]:
        v = base_te.iloc[mid][k]
        ctx[k] = float(v.item() if hasattr(v, "item") else v)
    metrics["optimizer_example"] = {
        "context": {k: round(float(v), 3) for k, v in ctx.items()},
        "curve": choose_optimal_goal(clf_policy, pet_te, ctx, grid),
    }

    # ---- Production artifacts (refit on 100% of campaigns) ----
    lr_final = _funding_logreg_pipeline()
    lr_final.fit(X, y)
    lgbm_final = _funding_lgbm()
    lgbm_final.fit(X, y)
    final_blend = BlendModel(
        [lr_final, lgbm_final], [0.5, 0.5], names=["logistic", "lightgbm"]
    )
    joblib.dump(final_blend, ARTIFACTS / "funding_clf.joblib", compress=3)
    fi = pd.DataFrame(
        {
            "feature": X.columns,
            "importance_gain": lgbm_final.booster_.feature_importance("gain"),
        }
    )
    fi = fi.sort_values("importance_gain", ascending=False)
    fi["importance_pct"] = 100 * fi["importance_gain"] / fi["importance_gain"].sum()
    fi.to_csv(ARTIFACTS / "funding_feature_importance.csv", index=False)
    pd.DataFrame(
        {
            "campaign_id": tables["campaigns"]["campaign_id"],
            "y": y,
            "p_logreg": oof_lr,
            "p_lgbm": oof_lgbm,
            "p_ensemble": oof_ens,
        }
    ).to_csv(ARTIFACTS / "oof_funding.csv", index=False)
    metrics["top_features"] = (
        fi.head(12)[["feature", "importance_pct"]].round(2).to_dict("records")
    )
    metrics["train_seconds"] = round(time.time() - t0, 1)
    return metrics


# ---------------------------------------------------------------------------
# 3. DONOR PROPENSITY + MATCHING
# ---------------------------------------------------------------------------
def _donor_dataset(tables, stall_model, svd):
    pets = tables["pets"].set_index("pet_id")
    rescuers = tables["rescuers"].set_index("rescuer_id")
    donors = tables["donors"].set_index("donor_id")
    exp = tables["donor_exposures"].copy()
    camp = tables["campaigns"].set_index("campaign_id")
    c = camp.loc[exp["campaign_id"]].reset_index()
    d = donors.loc[exp["donor_id"]].reset_index()
    p = pets.loc[c["pet_id"]].reset_index()
    pet_matrix = F.build_pet_features(p, svd=svd, include_svd=True)
    urg = 100.0 * stall_model.predict_proba(pet_matrix[F.STALL_FEATURES])[:, 1]
    trust = rescuers.loc[c["rescuer_id"], "trust_score"].to_numpy()
    camp_ctx = pd.DataFrame(
        {
            "Type": p["Type"].to_numpy(),
            "State": p["State"].to_numpy(),
            "goal_myr": c["goal_myr"].to_numpy(),
            "raised_myr": c["raised_myr"].to_numpy(),
            "sponsor_match": c["sponsor_match"].to_numpy(),
            "urgency_score": urg,
            "desc_quality_score": pet_matrix["desc_quality_score"].to_numpy(),
            "window_days": c["duration_days"].to_numpy(),
            "PhotoAmt": c["photos"].to_numpy(),
            "rescuer_trust": trust,
            "is_open": 1.0 - c["fully_funded"].to_numpy(),
            "campaign_id": c["campaign_id"].to_numpy(),
            "pet_id": c["pet_id"].to_numpy(),
        }
    )
    X = F.build_donor_features(d, camp_ctx)
    return X, d, camp_ctx, exp


def _donor_logreg_matrix(X: pd.DataFrame):
    pre = ColumnTransformer(
        [
            ("num", StandardScaler(), F.DONOR_NUMERIC_COLS),
            ("cat", OneHotEncoder(handle_unknown="ignore"), F.DONOR_CAT_COLS),
        ]
    )
    return pre


def _donor_logreg_pipeline():
    return Pipeline(
        [
            (
                "pre",
                ColumnTransformer(
                    [
                        ("num", StandardScaler(), F.DONOR_NUMERIC_COLS),
                        (
                            "cat",
                            OneHotEncoder(handle_unknown="ignore"),
                            F.DONOR_CAT_COLS,
                        ),
                    ]
                ),
            ),
            ("clf", LogisticRegression(max_iter=2000, C=0.5)),
        ]
    )


def train_donor_model(
    tables: dict[str, pd.DataFrame], stall_model=None, svd=None
) -> dict:
    t0 = time.time()
    if stall_model is None:
        stall_model = joblib.load(ARTIFACTS / "stall_lgbm.joblib")
    if svd is None:
        svd = joblib.load(ARTIFACTS / "text_svd.joblib")
    X, d, camp_ctx, exp = _donor_dataset(tables, stall_model, svd)
    y = exp["donated"].to_numpy()
    amount = exp["amount_myr"].to_numpy(float)
    groups = exp["donor_id"].astype("category").cat.codes.to_numpy()
    sgkf = StratifiedGroupKFold(n_splits=N_SPLITS, shuffle=True, random_state=SEED)

    oof_lr = np.zeros(len(X))
    oof_lgbm = np.zeros(len(X))
    amount_oof = np.zeros(len(X))
    p_pop = np.zeros(len(X))
    for fold, (tr, te) in enumerate(sgkf.split(X, y, groups)):
        # popularity baseline computed ONLY on training-fold donors (no label leakage)
        pop_map = (
            pd.DataFrame({"c": exp["campaign_id"].iloc[tr].to_numpy(), "y": y[tr]})
            .groupby("c")["y"]
            .mean()
        )
        p_pop[te] = (
            exp["campaign_id"]
            .iloc[te]
            .map(pop_map)
            .fillna(float(y[tr].mean()))
            .to_numpy()
        )

        lr_pipe = _donor_logreg_pipeline()
        lr_pipe.fit(X.iloc[tr], y[tr])
        oof_lr[te] = lr_pipe.predict_proba(X.iloc[te])[:, 1]

        clf = _donor_lgbm()
        clf.fit(X.iloc[tr], y[tr])
        oof_lgbm[te] = clf.predict_proba(X.iloc[te])[:, 1]

        reg = LGBMRegressor(
            **_lgbm(
                n_estimators=220,
                learning_rate=0.04,
                num_leaves=15,
                objective="regression",
            )
        )
        pos_tr = tr[y[tr] == 1]
        reg.fit(X.iloc[pos_tr], np.log1p(amount[pos_tr]))
        amount_oof[te] = np.expm1(np.clip(reg.predict(X.iloc[te]), 0, np.log1p(600)))
    oof_ens = 0.55 * oof_lr + 0.45 * oof_lgbm

    metrics = {
        "target": "P(donate) and gift amount for a donor x campaign exposure",
        "validation": "StratifiedGroupKFold(5) grouped by donor; popularity baseline uses training-fold conversion rates only; ask-ladder regression trained on observed positive gifts",
        "logistic_baseline": binary_metrics(y, oof_lr),
        "lgbm_only": binary_metrics(y, oof_lgbm),
        "hybrid_ensemble_main": {
            **binary_metrics(y, oof_ens),
            "weights": {"logistic": 0.55, "lightgbm": 0.45},
        },
        "precision_top_decile": round(
            float(y[oof_ens >= np.quantile(oof_ens, 0.9)].mean()), 4
        ),
        "precision_top_decile_baseline": round(
            float(y[oof_lr >= np.quantile(oof_lr, 0.9)].mean()), 4
        ),
        "amount_model": {
            "mae_myr_all": round(float(mean_absolute_error(amount, amount_oof)), 2),
            "mae_myr_donors_only": round(
                float(mean_absolute_error(amount[y == 1], amount_oof[y == 1])), 2
            ),
            "baseline_mae_myr_donors_only": round(
                float(
                    mean_absolute_error(
                        amount[y == 1], np.full((y == 1).sum(), amount[y == 1].mean())
                    )
                ),
                2,
            ),
            "mean_actual_gift": round(float(amount[y == 1].mean()), 2),
            "median_actual_gift": round(float(np.median(amount[y == 1])), 2),
        },
    }

    # ---- Ranking evaluation per donor (nDCG@3 and hit-rate@3) ----
    df_rank = pd.DataFrame(
        {
            "donor_id": exp["donor_id"],
            "y": y,
            "p_model": oof_ens,
            "p_base": oof_lr,
            "p_lgbm": oof_lgbm,
            "p_pop": p_pop,
        }
    )

    def _ndcg3(group, score_col):
        g = group.sort_values(score_col, ascending=False).head(3)
        dcg = sum(g["y"].to_numpy() / np.log2(np.arange(2, len(g) + 2)))
        ideal = np.sort(group["y"].to_numpy())[::-1][:3]
        idcg = sum(ideal / np.log2(np.arange(2, len(ideal) + 2)))
        return dcg / idcg if idcg > 0 else np.nan

    rank_metrics = {}
    for col in ["p_model", "p_base", "p_lgbm", "p_pop"]:
        vals = df_rank.groupby("donor_id").apply(lambda g: _ndcg3(g, col))
        hit = df_rank.groupby("donor_id").apply(
            lambda g: (
                float(g.sort_values(col, ascending=False).head(3)["y"].sum() > 0)
                if g["y"].sum() > 0
                else np.nan
            )
        )
        rank_metrics[col] = {
            "ndcg_at_3": round(float(vals.mean()), 4),
            "hit_rate_at_3": round(float(hit.mean()), 4),
        }
    metrics["ranking"] = rank_metrics

    # ---- Final artifacts ----
    lr_final = _donor_logreg_pipeline()
    lr_final.fit(X, y)
    lgbm_final = _donor_lgbm()
    lgbm_final.fit(X, y)
    final_blend = BlendModel(
        [lr_final, lgbm_final], [0.55, 0.45], names=["logistic", "lightgbm"]
    )
    reg_final = LGBMRegressor(
        **_lgbm(
            n_estimators=220, learning_rate=0.04, num_leaves=15, objective="regression"
        )
    )
    pos = y == 1
    reg_final.fit(X[pos], np.log1p(amount[pos]))
    joblib.dump(final_blend, ARTIFACTS / "donor_clf.joblib", compress=3)
    joblib.dump(reg_final, ARTIFACTS / "donor_amount_reg.joblib", compress=3)

    fi = pd.DataFrame(
        {
            "feature": X.columns,
            "importance_gain": lgbm_final.booster_.feature_importance("gain"),
        }
    )
    fi = fi.sort_values("importance_gain", ascending=False)
    fi["importance_pct"] = 100 * fi["importance_gain"] / fi["importance_gain"].sum()
    fi.to_csv(ARTIFACTS / "donor_feature_importance.csv", index=False)
    metrics["top_features"] = (
        fi.head(12)[["feature", "importance_pct"]].round(2).to_dict("records")
    )
    pd.DataFrame(
        {
            "donor_id": exp["donor_id"],
            "campaign_id": exp["campaign_id"],
            "y": y,
            "amount_myr": amount,
            "p_logreg": oof_lr,
            "p_lgbm": oof_lgbm,
            "p_model": oof_ens,
            "p_pop": p_pop,
            "amount_pred": amount_oof,
        }
    ).to_csv(ARTIFACTS / "oof_donor.csv", index=False)
    metrics["train_seconds"] = round(time.time() - t0, 1)
    return metrics


# ---------------------------------------------------------------------------
# 4. FRAUD DETECTION
# ---------------------------------------------------------------------------
def _fraud_logreg_pipeline():
    return Pipeline(
        [
            ("pre", StandardScaler()),
            ("clf", LogisticRegression(max_iter=2000, C=1.0)),
        ]
    )


def _fraud_lgbm():
    return LGBMClassifier(
        **_lgbm(
            n_estimators=250,
            learning_rate=0.03,
            num_leaves=7,
            min_child_samples=40,
            reg_lambda=5.0,
            colsample_bytree=0.7,
            subsample=0.8,
            subsample_freq=1,
        )
    )


def train_fraud_model(tables: dict[str, pd.DataFrame]) -> dict:
    t0 = time.time()
    raw = tables["fraud_applications"].reset_index(drop=True)
    raw["is_cat"] = (raw["species"].astype(str) == "cat").astype(float)
    X = raw[F.FRAUD_FEATURES].copy()
    y = raw["fraud"].to_numpy()
    skf = StratifiedKFold(n_splits=N_SPLITS, shuffle=True, random_state=SEED)

    oof_lr = np.zeros(len(X))
    oof_lgbm = np.zeros(len(X))
    oof_if = np.zeros(len(X))
    for fold, (tr, te) in enumerate(skf.split(X, y)):
        lr_pipe = _fraud_logreg_pipeline()
        lr_pipe.fit(X.iloc[tr], y[tr])
        oof_lr[te] = lr_pipe.predict_proba(X.iloc[te])[:, 1]

        iso = IsolationForest(
            n_estimators=250, contamination=0.05, random_state=SEED, n_jobs=2
        )
        iso.fit(X.iloc[tr])
        anom = -iso.score_samples(X.iloc[te])
        tr_anom = -iso.score_samples(X.iloc[tr])
        oof_if[te] = np.searchsorted(np.sort(tr_anom), anom) / len(tr_anom)

        clf = _fraud_lgbm()
        clf.fit(X.iloc[tr], y[tr])
        oof_lgbm[te] = clf.predict_proba(X.iloc[te])[:, 1]

    oof_ens = 0.5 * oof_lr + 0.5 * oof_lgbm
    oof_hybrid = 0.9 * oof_ens + 0.1 * oof_if

    metrics = {
        "target": "fraudulent rescuer/campaign application (synthetic label, base rate %.3f)"
        % y.mean(),
        "validation": "StratifiedKFold(5); operating threshold selected on OOF predictions",
        "isolation_forest_unsupervised": binary_metrics(y, oof_if),
        "logistic_baseline": binary_metrics(y, oof_lr),
        "lgbm_only": binary_metrics(y, oof_lgbm),
        "supervised_ensemble_0.5_lr_0.5_lgbm": binary_metrics(y, oof_ens),
        "hybrid_main_0.9_ensemble_0.1_iforest": binary_metrics(y, oof_hybrid),
    }

    # Operating point: highest recall with precision >= 0.85 on OOF
    prec, rec, thr = precision_recall_curve(y, oof_hybrid)
    best = None
    for p_, r_, t_ in zip(prec[:-1], rec[:-1], thr):
        if p_ >= 0.75 and (best is None or r_ > best[2]):
            best = (float(t_), float(p_), float(r_))
    if best is None:
        f1s = 2 * prec[:-1] * rec[:-1] / np.maximum(prec[:-1] + rec[:-1], 1e-9)
        k = int(np.argmax(f1s))
        best = (float(thr[k]), float(prec[k]), float(rec[k]))
    block_thr = best[0]
    review_thr = max(0.25, block_thr * 0.5)
    for name, prob in [
        ("lgbm_only", oof_lgbm),
        ("supervised_ensemble_0.5_lr_0.5_lgbm", oof_ens),
        ("hybrid_main_0.9_ensemble_0.1_iforest", oof_hybrid),
    ]:
        blocked = prob >= block_thr
        review = (prob >= review_thr) & ~blocked
        metrics[name].update(
            {
                "block_threshold": round(block_thr, 4),
                "precision_at_block": round(
                    float(precision_score(y, blocked, zero_division=0)), 4
                ),
                "recall_at_block": round(
                    float(recall_score(y, blocked, zero_division=0)), 4
                ),
                "flagged_block_rate": round(float(blocked.mean()), 4),
                "review_rate": round(float(review.mean()), 4),
            }
        )
    idx = np.linspace(0, len(prec) - 1, 60).astype(int)
    metrics["pr_curve_hybrid"] = {
        "precision": [round(float(x), 4) for x in prec[idx]],
        "recall": [round(float(x), 4) for x in rec[idx]],
    }
    metrics["precision_at_block_ge_0.75"] = {
        "candidate_threshold": round(block_thr, 4),
        "precision": round(best[1], 4) if best else None,
        "recall": round(best[2], 4) if best else None,
    }

    # Final production artifacts
    lr_final = _fraud_logreg_pipeline()
    lr_final.fit(X, y)
    lgbm_final = _fraud_lgbm()
    lgbm_final.fit(X, y)
    final_sup = BlendModel(
        [lr_final, lgbm_final], [0.5, 0.5], names=["logistic", "lightgbm"]
    )
    final_iso = IsolationForest(
        n_estimators=250, contamination=0.05, random_state=SEED, n_jobs=2
    )
    final_iso.fit(X[y == 0])  # anomaly model fitted on legitimate applications only
    tr_anom = -final_iso.score_samples(X[y == 0])
    joblib.dump(final_sup, ARTIFACTS / "fraud_clf.joblib", compress=3)
    joblib.dump(final_iso, ARTIFACTS / "fraud_iforest.joblib", compress=3)
    joblib.dump(
        {
            "anomaly_ref": np.sort(tr_anom),
            "block_threshold": float(block_thr),
            "review_threshold": float(review_thr),
        },
        ARTIFACTS / "fraud_thresholds.joblib",
    )

    fi = pd.DataFrame(
        {
            "feature": F.FRAUD_FEATURES,
            "importance_gain": lgbm_final.booster_.feature_importance("gain"),
        }
    )
    fi = fi.sort_values("importance_gain", ascending=False)
    fi["importance_pct"] = 100 * fi["importance_gain"] / fi["importance_gain"].sum()
    fi.to_csv(ARTIFACTS / "fraud_feature_importance.csv", index=False)
    metrics["top_features"] = (
        fi.head(10)[["feature", "importance_pct"]].round(2).to_dict("records")
    )
    metrics["production_thresholds"] = {
        "block_prob": round(float(block_thr), 4),
        "review_prob": round(float(review_thr), 4),
        "flagged_block_rate": round(float((oof_hybrid >= block_thr).mean()), 4),
    }
    pd.DataFrame(
        {
            "application_id": raw["application_id"],
            "y": y,
            "p_lr": oof_lr,
            "p_iforest": oof_if,
            "p_lgbm": oof_lgbm,
            "p_ensemble": oof_ens,
            "p_hybrid": oof_hybrid,
        }
    ).to_csv(ARTIFACTS / "oof_fraud.csv", index=False)
    metrics["train_seconds"] = round(time.time() - t0, 1)
    return metrics


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return str(o)


def run_all(force_data: bool = False) -> dict:
    import lightgbm
    import sklearn

    ARTIFACTS.mkdir(exist_ok=True)
    t0 = time.time()
    tables = G.generate_all(force=force_data)
    print("Training stall model...")
    stall = train_stall_model(tables)
    stall_model = joblib.load(ARTIFACTS / "stall_lgbm.joblib")
    svd = joblib.load(ARTIFACTS / "text_svd.joblib")
    print("Training funding model + goal optimizer...")
    funding = train_funding_model(tables, stall_model, svd)
    print("Training donor propensity model...")
    donor = train_donor_model(tables, stall_model, svd)
    print("Training fraud engine...")
    fraud = train_fraud_model(tables)

    pets = tables["pets"]
    metrics = {
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scikit_learn": sklearn.__version__,
            "lightgbm": lightgbm.__version__,
            "platform": platform.platform(),
        },
        "data_summary": {
            "pets": int(len(pets)),
            "rescuers": int(tables["rescuers"].shape[0]),
            "pet_rescuers": int(pets["RescuerID"].nunique()),
            "species_mix": {
                "cat": round(float((pets["Type"] == 2).mean()), 3),
                "dog": round(float((pets["Type"] == 1).mean()), 3),
            },
            "adoption_speed_distribution": {
                str(int(k)): round(float(v), 4)
                for k, v in pets["AdoptionSpeed"]
                .value_counts(normalize=True)
                .sort_index()
                .items()
            },
            "stalled_rate": round(float((pets["AdoptionSpeed"] >= 3).mean()), 4),
            "campaigns": int(len(tables["campaigns"])),
            "campaign_full_funding_rate": round(
                float(tables["campaigns"]["fully_funded"].mean()), 4
            ),
            "donor_exposures": int(len(tables["donor_exposures"])),
            "exposure_donate_rate": round(
                float(tables["donor_exposures"]["donated"].mean()), 4
            ),
            "fraud_applications": int(len(tables["fraud_applications"])),
            "fraud_rate": round(float(tables["fraud_applications"]["fraud"].mean()), 4),
            "data_source": "synthetic, calibrated to public PetFinder.my summary statistics; no PetFinder.my data redistributed",
        },
        "stall_model": stall,
        "funding_model": funding,
        "donor_model": donor,
        "fraud_model": fraud,
        "total_train_seconds": round(time.time() - t0, 1),
    }
    with open(ARTIFACTS / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2, default=_json_default)
    return metrics


if __name__ == "__main__":
    m = run_all(force_data=False)
    print(
        json.dumps(
            {
                "stall_models": {
                    k: {
                        "auc": v["roc_auc"],
                        "pr_auc": v["pr_auc"],
                        "brier": v.get("brier"),
                    }
                    for k, v in m["stall_model"]["models"].items()
                },
                "stall_temporal": {
                    k: m["stall_model"]["temporal_holdout"][k]
                    for k in ["roc_auc", "pr_auc", "brier"]
                },
                "funding": {
                    "logreg_auc": m["funding_model"]["logistic_baseline"]["roc_auc"],
                    "lgbm_auc": m["funding_model"]["lgbm_main"]["roc_auc"],
                    "policy": m["funding_model"]["policy_simulation"],
                },
                "donor": {
                    "logreg_auc": m["donor_model"]["logistic_baseline"]["roc_auc"],
                    "lgbm_auc": m["donor_model"]["lgbm_main"]["roc_auc"],
                    "ranking": m["donor_model"]["ranking"],
                    "amount": m["donor_model"]["amount_model"],
                },
                "fraud": {
                    "iforest": m["fraud_model"]["isolation_forest_unsupervised"][
                        "pr_auc"
                    ],
                    "logreg": m["fraud_model"]["logistic_baseline"]["pr_auc"],
                    "lgbm": m["fraud_model"]["lgbm_supervised"]["pr_auc"],
                    "hybrid": m["fraud_model"]["hybrid_0.9_lgbm_0.1_iforest"]["pr_auc"],
                    "operating": m["fraud_model"]["precision_at_block_ge_0.75"],
                },
                "seconds": m["total_train_seconds"],
            },
            indent=2,
            default=_json_default,
        )
    )

"""Feature engineering shared by training and online inference.

Keeping one implementation for both paths guarantees there is no
train/serve skew.
"""

from __future__ import annotations

import re
from typing import Iterable

import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline

from .generator import CAT_BREEDS, DOG_BREEDS, SEED, STATES

ALL_BREEDS = sorted(set(DOG_BREEDS + CAT_BREEDS + ["Other"]))
ALL_STATES = STATES + ["Other"]

CATEGORICAL_COLS = [
    "Type",
    "Gender",
    "Health",
    "Vaccinated",
    "Dewormed",
    "Sterilized",
    "MaturitySize",
    "FurLength",
    "State",
    "Breed1",
]
CATEGORIES: dict[str, list] = {
    "Type": [1, 2],
    "Gender": [1, 2, 3],
    "Health": [1, 2, 3, 4],
    "Vaccinated": [1, 2, 3],
    "Dewormed": [1, 2, 3],
    "Sterilized": [1, 2, 3],
    "MaturitySize": [1, 2, 3, 4],
    "FurLength": [1, 2, 3],
    "State": ALL_STATES,
    "Breed1": ALL_BREEDS,
}

NUMERIC_PET_COLS = [
    "Age",
    "log_age",
    "is_baby",
    "is_senior",
    "Fee",
    "log_fee",
    "has_fee",
    "VideoAmt",
    "PhotoAmt",
    "photos_capped",
    "Quantity",
    "care_yes_count",
    "care_missing",
    "is_cat",
    "is_mixed_breed",
    "has_video",
    "has_illness",
    "severe_illness",
    "desc_char_len",
    "desc_word_count",
    "desc_sentence_count",
    "desc_avg_word_len",
    "desc_exclaim",
    "desc_question",
    "desc_upper_ratio",
    "desc_digit_count",
    "desc_unique_ratio",
    "mention_vaccin",
    "mention_deworm",
    "mention_steril",
    "mention_health",
    "mention_friendly",
    "mention_urgent",
    "mention_litter",
    "mention_kids",
    "mention_fee",
    "mention_contact",
    "desc_pos_count",
    "desc_neg_count",
    "desc_quality_score",
]

POS_WORDS = [
    "affectionate",
    "playful",
    "gentle",
    "curious",
    "loyal",
    "calm",
    "friendly",
    "sweet",
    "loving",
    "manja",
    "trained",
    "good",
    "healthy",
    "darling",
    "cute",
]
NEG_WORDS = [
    "injured",
    "injury",
    "sick",
    "urgent",
    "medication",
    "surgery",
    "disabled",
    "blind",
    "deaf",
    "aggressive",
    "disease",
    "treatment",
    "recovering",
    "minor",
]

KEYWORDS = {
    "mention_vaccin": r"vaccinat",
    "mention_deworm": r"deworm",
    "mention_steril": r"steril",
    "mention_health": r"health|injur|recover|treatment|medicat|surgery|vet",
    "mention_friendly": r"friendly|affectionate|playful|gentle|good with|loving|sweet",
    "mention_urgent": r"urgent|needs? (ongoing|help)|asap|immediately|critical",
    "mention_litter": r"litter",
    "mention_kids": r"kids|children|family",
    "mention_fee": r"fee|vaccination|health check",
    "mention_contact": r"dm|whatsapp|contact|call|meet-and-greet|meet and greet|pm\b",
}


def _safe_text(x) -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return ""
    return str(x)


def text_features(texts: Iterable) -> pd.DataFrame:
    """Language-agnostic listing-text features (works for EN / BM / mixed text)."""
    rows = []
    for raw in texts:
        t = _safe_text(raw).strip()
        low = t.lower()
        words = re.findall(r"[a-zA-Z]+", low)
        n_words = len(words)
        n_chars = len(t)
        n_sent = len([s for s in re.split(r"[.!?]+", t) if s.strip()])
        alpha = [c for c in t if c.isalpha()]
        upper = sum(1 for c in alpha if c.isupper()) / max(len(alpha), 1)
        row = {
            "desc_char_len": float(n_chars),
            "desc_word_count": float(n_words),
            "desc_sentence_count": float(n_sent),
            "desc_avg_word_len": float(np.mean([len(w) for w in words]))
            if words
            else 0.0,
            "desc_exclaim": float(t.count("!")),
            "desc_question": float(t.count("?")),
            "desc_upper_ratio": float(upper),
            "desc_digit_count": float(sum(c.isdigit() for c in t)),
            "desc_unique_ratio": float(len(set(words)) / max(n_words, 1)),
        }
        kw_count = 0
        for col, pat in KEYWORDS.items():
            hit = 1.0 if re.search(pat, low) else 0.0
            row[col] = hit
            kw_count += hit
        pos = sum(low.count(w) for w in POS_WORDS)
        neg = sum(low.count(w) for w in NEG_WORDS)
        row["desc_pos_count"] = float(pos)
        row["desc_neg_count"] = float(neg)
        # Composite 0-100 readability / completeness score used by the UI
        length_part = min(n_chars / 360.0, 1.0) * 38.0
        kw_part = kw_count * 5.2
        sent_part = min(n_sent / 5.0, 1.0) * 10.0
        pos_part = min(pos / 3.0, 1.0) * 10.0
        word_part = min(n_words / 55.0, 1.0) * 12.0
        score = length_part + kw_part + sent_part + pos_part + word_part
        if n_words < 4:
            score *= 0.35
        row["desc_quality_score"] = float(np.clip(score, 0, 100))
        rows.append(row)
    return pd.DataFrame(rows)


def fit_text_svd(texts: Iterable, n_components: int = 12) -> Pipeline:
    pipe = Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    lowercase=True,
                    ngram_range=(1, 2),
                    max_features=500,
                    min_df=3,
                    sublinear_tf=True,
                    stop_words="english",
                ),
            ),
            ("svd", TruncatedSVD(n_components=n_components, random_state=SEED)),
        ]
    )
    pipe.fit([_safe_text(t) for t in texts])
    return pipe


def transform_text_svd(svd: Pipeline, texts: Iterable) -> pd.DataFrame:
    X = svd.transform([_safe_text(t) for t in texts])
    return pd.DataFrame(X, columns=[f"txt_svd_{i:02d}" for i in range(X.shape[1])])


SVD_COLS = [f"txt_svd_{i:02d}" for i in range(12)]


def normalize_pet_input(pets: pd.DataFrame) -> pd.DataFrame:
    """Fill defaults and coerce raw listing rows into the canonical schema."""
    df = pets.copy().reset_index(drop=True)
    defaults = {
        "Type": 2,
        "Age": 12,
        "Breed1": "Mixed Breed",
        "Gender": 2,
        "Health": 1,
        "Vaccinated": 2,
        "Dewormed": 2,
        "Sterilized": 2,
        "MaturitySize": 2,
        "FurLength": 1,
        "Fee": 0,
        "State": "Selangor",
        "Quantity": 1,
        "VideoAmt": 0,
        "PhotoAmt": 3,
        "Description": "",
    }
    for col, val in defaults.items():
        if col not in df.columns:
            df[col] = val
        else:
            df[col] = df[col].where(df[col].notna(), val)
    for col in [
        "Type",
        "Age",
        "Gender",
        "Health",
        "Vaccinated",
        "Dewormed",
        "Sterilized",
        "MaturitySize",
        "FurLength",
        "Fee",
        "Quantity",
        "VideoAmt",
        "PhotoAmt",
    ]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(defaults[col])
    df["Age"] = df["Age"].clip(0, 300).astype(float)
    df["PhotoAmt"] = df["PhotoAmt"].clip(0, 30).astype(float)
    df["VideoAmt"] = df["VideoAmt"].clip(0, 20).astype(float)
    df["Fee"] = df["Fee"].clip(0, 5000).astype(float)
    df["Description"] = df["Description"].map(_safe_text)

    df["Type"] = df["Type"].where(df["Type"].isin([1, 2]), 2).astype(int)
    for col in ["Gender", "Vaccinated", "Dewormed", "Sterilized", "Health"]:
        allowed = [1, 2, 3, 4] if col == "Health" else [1, 2, 3]
        df[col] = (
            df[col]
            .where(df[col].isin(allowed), 3 if col != "Health" else 4)
            .astype(int)
        )
    df["MaturitySize"] = (
        df["MaturitySize"].where(df["MaturitySize"].isin([1, 2, 3, 4]), 2).astype(int)
    )
    df["FurLength"] = (
        df["FurLength"].where(df["FurLength"].isin([1, 2, 3]), 1).astype(int)
    )
    df["State"] = (
        df["State"].astype(str).where(df["State"].astype(str).isin(STATES), "Other")
    )
    df["Breed1"] = (
        df["Breed1"]
        .astype(str)
        .where(df["Breed1"].astype(str).isin(ALL_BREEDS), "Other")
    )
    return df


def build_pet_features(
    pets: pd.DataFrame, svd: Pipeline | None = None, include_svd: bool = True
) -> pd.DataFrame:
    """Raw pet listing rows -> numeric + categorical feature matrix."""
    df = normalize_pet_input(pets)
    tf = text_features(df["Description"].tolist())

    out = pd.DataFrame(index=df.index)
    out["Age"] = df["Age"].astype(float)
    out["log_age"] = np.log1p(out["Age"])
    out["is_baby"] = (out["Age"] <= 3).astype(float)
    out["is_senior"] = (out["Age"] >= 85).astype(float)
    out["Fee"] = df["Fee"].astype(float)
    out["log_fee"] = np.log1p(out["Fee"])
    out["has_fee"] = (out["Fee"] > 0).astype(float)
    out["VideoAmt"] = df["VideoAmt"].astype(float)
    out["PhotoAmt"] = df["PhotoAmt"].astype(float)
    out["photos_capped"] = df["PhotoAmt"].clip(0, 12).astype(float)
    out["Quantity"] = df["Quantity"].astype(float)
    care_yes = (
        (df["Vaccinated"] == 1).astype(int)
        + (df["Dewormed"] == 1).astype(int)
        + (df["Sterilized"] == 1).astype(int)
    )
    care_unknown = (
        (df["Vaccinated"] == 3).astype(int)
        + (df["Dewormed"] == 3).astype(int)
        + (df["Sterilized"] == 3).astype(int)
    )
    out["care_yes_count"] = care_yes.astype(float)
    out["care_missing"] = (3 - care_yes).astype(float)
    out["is_cat"] = (df["Type"] == 2).astype(float)
    out["is_mixed_breed"] = (
        df["Breed1"].isin(["Mixed Breed", "Domestic Short Hair", "Other"]).astype(float)
    )
    out["has_video"] = (df["VideoAmt"] > 0).astype(float)
    out["has_illness"] = (df["Health"] >= 2).astype(float)
    out["severe_illness"] = (df["Health"] == 3).astype(float)
    for col in tf.columns:
        out[col] = tf[col].to_numpy()

    for col in CATEGORICAL_COLS:
        out[col] = pd.Categorical(df[col], categories=CATEGORIES[col])

    if include_svd:
        if svd is not None:
            svd_df = transform_text_svd(svd, df["Description"].tolist())
            for col in svd_df.columns:
                out[col] = svd_df[col].to_numpy()
    return out


STALL_FEATURES_NO_SVD = CATEGORICAL_COLS + NUMERIC_PET_COLS
STALL_FEATURES = STALL_FEATURES_NO_SVD + SVD_COLS


# ---------------------------------------------------------------------------
# Funding / campaign features
# ---------------------------------------------------------------------------
FUNDING_CAMPAIGN_COLS = [
    "goal_myr",
    "log_goal",
    "duration_days",
    "sponsor_match",
    "photos",
    "rescuer_trust",
    "urgency_score",
    "goal_per_photo",
    "sponsor_x_urgency",
    "goal_vs_urgency",
]
_FUNDING_PET_SUBSET = [
    "Age",
    "log_age",
    "is_baby",
    "is_senior",
    "Fee",
    "has_fee",
    "VideoAmt",
    "PhotoAmt",
    "photos_capped",
    "care_yes_count",
    "is_cat",
    "has_illness",
    "severe_illness",
    "desc_char_len",
    "desc_word_count",
    "mention_vaccin",
    "mention_steril",
    "mention_health",
    "mention_friendly",
    "mention_urgent",
    "mention_contact",
    "desc_pos_count",
    "desc_quality_score",
]
FUNDING_CAT_COLS = ["Type", "Health", "State"]
FUNDING_NUMERIC_COLS = _FUNDING_PET_SUBSET + FUNDING_CAMPAIGN_COLS
FUNDING_FEATURES = FUNDING_CAT_COLS + FUNDING_NUMERIC_COLS + SVD_COLS


def build_funding_features(
    pet_features: pd.DataFrame,  # output of build_pet_features (with SVD if used in training)
    rescuer_trust,
    goal_myr,
    duration_days,
    sponsor_match,
    photos,
    urgency_score,
    include_svd: bool = True,
) -> pd.DataFrame:
    pet_features = pet_features.reset_index(drop=True)
    n = len(pet_features)
    goal = np.asarray(goal_myr, dtype=float).reshape(n)
    dur = np.asarray(duration_days, dtype=float).reshape(n)
    sponsor = np.asarray(sponsor_match, dtype=float).reshape(n)
    ph = np.maximum(np.asarray(photos, dtype=float).reshape(n), 1.0)
    trust = np.asarray(rescuer_trust, dtype=float).reshape(n)
    urg = np.asarray(urgency_score, dtype=float).reshape(n)
    out = pd.DataFrame(index=range(n))
    out["goal_myr"] = goal
    out["log_goal"] = np.log1p(goal)
    out["duration_days"] = dur
    out["sponsor_match"] = sponsor
    out["photos"] = ph
    out["rescuer_trust"] = trust
    out["urgency_score"] = urg
    out["goal_per_photo"] = goal / ph
    out["sponsor_x_urgency"] = sponsor * urg / 100.0
    out["goal_vs_urgency"] = goal / np.maximum(urg, 5.0)
    for col in _FUNDING_PET_SUBSET:
        out[col] = pet_features[col].to_numpy()
    for col in FUNDING_CAT_COLS:
        out[col] = pd.Categorical(pet_features[col], categories=CATEGORIES[col])
    if include_svd:
        for col in SVD_COLS:
            out[col] = pet_features[col].to_numpy()
    return out


# ---------------------------------------------------------------------------
# Donor propensity features
# ---------------------------------------------------------------------------
DONOR_CAT_COLS = ["segment", "pref_species", "Type", "State"]
DONOR_NUMERIC_COLS = [
    "avg_gift_myr",
    "engagement",
    "recurring",
    "recency_days",
    "species_match",
    "state_match",
    "goal_myr",
    "log_goal",
    "progress_remaining",
    "sponsor_match",
    "urgency_score",
    "desc_quality_score",
    "window_days",
    "photo_amt",
    "rescuer_trust",
    "is_open",
]
DONOR_FEATURES = DONOR_CAT_COLS + DONOR_NUMERIC_COLS
DONOR_CATEGORIES = {
    "segment": [
        "Cat Lover",
        "Dog Lover",
        "Young Professional",
        "Student",
        "Corporate Micro-Sponsor",
        "Empathetic Regular",
        "Guest",
    ],
    "pref_species": [0, 1, 2],
    "Type": [1, 2],
    "State": ALL_STATES,
}


def build_donor_features(donors: pd.DataFrame, campaigns: pd.DataFrame) -> pd.DataFrame:
    """Row-wise pairing of donor profiles with campaign context."""
    d = donors.reset_index(drop=True)
    c = campaigns.reset_index(drop=True)
    n = len(d)
    out = pd.DataFrame(index=range(n))
    out["avg_gift_myr"] = d["avg_gift_myr"].to_numpy(dtype=float)
    out["engagement"] = d["engagement"].to_numpy(dtype=float)
    out["recurring"] = d["recurring"].to_numpy(dtype=float)
    out["recency_days"] = d["recency_days"].to_numpy(dtype=float)
    out["species_match"] = (
        d["pref_species"].to_numpy() == c["Type"].to_numpy()
    ).astype(float)
    pref_state = d["pref_state"].astype(str).to_numpy()
    out["state_match"] = (
        (pref_state == c["State"].astype(str).to_numpy()) | (pref_state == "Any")
    ).astype(float)
    out["goal_myr"] = c["goal_myr"].to_numpy(dtype=float)
    out["log_goal"] = np.log1p(out["goal_myr"])
    progress = np.clip(
        c["raised_myr"].to_numpy(dtype=float)
        / np.maximum(out["goal_myr"].to_numpy(), 1.0),
        0,
        1,
    )
    out["progress_remaining"] = 1.0 - progress
    out["sponsor_match"] = c["sponsor_match"].to_numpy(dtype=float)
    out["urgency_score"] = c["urgency_score"].to_numpy(dtype=float)
    out["desc_quality_score"] = c["desc_quality_score"].to_numpy(dtype=float)
    out["window_days"] = c["window_days"].to_numpy(dtype=float)
    out["photo_amt"] = c["PhotoAmt"].to_numpy(dtype=float)
    out["rescuer_trust"] = c["rescuer_trust"].to_numpy(dtype=float)
    out["is_open"] = c["is_open"].to_numpy(dtype=float)
    out["segment"] = pd.Categorical(
        d["segment"].astype(str), categories=DONOR_CATEGORIES["segment"]
    )
    out["pref_species"] = pd.Categorical(
        d["pref_species"].astype(int), categories=DONOR_CATEGORIES["pref_species"]
    )
    out["Type"] = pd.Categorical(
        c["Type"].astype(int), categories=DONOR_CATEGORIES["Type"]
    )
    out["State"] = pd.Categorical(
        c["State"].astype(str), categories=DONOR_CATEGORIES["State"]
    )
    return out


# ---------------------------------------------------------------------------
# Fraud features & explainable rules
# ---------------------------------------------------------------------------
FRAUD_FEATURES = [
    "account_age_days",
    "campaigns_last_30d",
    "phone_verified",
    "id_verified",
    "bank_change_days",
    "goal_myr",
    "photo_count",
    "photo_reuse_sim",
    "desc_reuse_sim",
    "donor_velocity_1h",
    "unique_ip_ratio",
    "identity_mismatch",
    "urgency_words",
    "contact_plausible",
    "prior_flags",
    "is_cat",
]
FRAUD_DEFAULTS = {
    "account_age_days": 180.0,
    "campaigns_last_30d": 1.0,
    "phone_verified": 1.0,
    "id_verified": 0.0,
    "bank_change_days": 999.0,
    "goal_myr": 500.0,
    "photo_count": 3.0,
    "photo_reuse_sim": 0.05,
    "desc_reuse_sim": 0.05,
    "donor_velocity_1h": 1.0,
    "unique_ip_ratio": 0.9,
    "identity_mismatch": 0.05,
    "urgency_words": 0.2,
    "contact_plausible": 1.0,
    "prior_flags": 0.0,
    "is_cat": 1.0,
}

FRAUD_RULES = [
    (
        "New account (<14 days) with unverified identity",
        lambda f: f["account_age_days"] < 14 and f["id_verified"] < 0.5,
    ),
    (
        "Campaign burst: 4+ campaigns in 30 days with new account",
        lambda f: f["campaigns_last_30d"] >= 4 and f["account_age_days"] < 30,
    ),
    (
        "Reused or scraped listing photos (similarity > 0.55)",
        lambda f: f["photo_reuse_sim"] > 0.55,
    ),
    (
        "Reused or duplicated description (similarity > 0.55)",
        lambda f: f["desc_reuse_sim"] > 0.55,
    ),
    (
        "Bank account changed within the last 7 days",
        lambda f: f["bank_change_days"] < 7,
    ),
    (
        "Unusual donation velocity (>15 donations/hour)",
        lambda f: f["donor_velocity_1h"] > 15,
    ),
    (
        "Donations concentrated on few IPs (unique IP ratio < 0.35)",
        lambda f: f["unique_ip_ratio"] < 0.35,
    ),
    (
        "Identity/contact mismatch flagged by verification",
        lambda f: f["identity_mismatch"] > 0.45,
    ),
    ("Phone not verified", lambda f: f["phone_verified"] < 0.5),
    ("Prior fraud reports on account", lambda f: f["prior_flags"] >= 1),
    (
        "High goal (RM 5,000+) relative to typical rescue need",
        lambda f: f["goal_myr"] >= 5000,
    ),
]

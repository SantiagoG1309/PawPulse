"""PawPulse synthetic data generator.

All data produced here is SYNTHETIC and calibrated to publicly known summary
statistics of PetFinder.my's historical Kaggle datasets (species mix, age
profile, adoption-speed marginals, Malaysian states, listing attributes).
No PetFinder.my data is downloaded, scraped or redistributed.

Datasets produced (in ``data/``):
  rescuers.csv            rescuer / shelter profiles (trust, verification, state)
  pets.csv                9,000 pet listings with AdoptionSpeed (0..4)
  pets_internal.csv      latent DGP variables for evaluation only (not model features)
  campaigns.csv          2,900 historical fundraising campaigns + outcomes
  campaigns_internal.csv latent demand used for counterfactual policy simulation
  donor_exposures.csv    14,000 donor x campaign exposures with donate / amount
  donors.csv             600 donor profiles
  fraud_applications.csv 4,000 campaign/rescuer applications with fraud label
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
SEED = 2027

STATES = [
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
]
STATE_W = np.array(
    [
        0.22,
        0.14,
        0.09,
        0.12,
        0.09,
        0.05,
        0.06,
        0.05,
        0.05,
        0.05,
        0.04,
        0.02,
        0.02,
        0.02,
        0.005,
        0.005,
    ]
)
STATE_W = STATE_W / STATE_W.sum()
STATE_SPEED = {  # higher = slower adoption (demand proxies)
    "Selangor": -0.10,
    "Kuala Lumpur": -0.12,
    "Pulau Pinang": -0.06,
    "Johor": -0.02,
    "Perak": 0.02,
    "Melaka": 0.0,
    "Negeri Sembilan": 0.03,
    "Pahang": 0.08,
    "Sabah": 0.22,
    "Sarawak": 0.18,
    "Kedah": 0.08,
    "Kelantan": 0.16,
    "Terengganu": 0.14,
    "Putrajaya": -0.05,
    "Labuan": 0.18,
    "Perlis": 0.14,
}
STATE_DEMAND = {s: -0.55 * v for s, v in STATE_SPEED.items()}

DOG_BREEDS = [
    "Mixed Breed",
    "Labrador Retriever",
    "Poodle",
    "Shih Tzu",
    "German Shepherd",
    "Golden Retriever",
    "Rottweiler",
    "Pug",
    "Siberian Husky",
    "Terrier",
    "Dachshund",
    "Beagle",
    "Doberman",
    "Pomeranian",
    "Toy Poodle",
]
CAT_BREEDS = [
    "Mixed Breed",
    "Domestic Short Hair",
    "Persian",
    "Siamese",
    "British Shorthair",
    "Maine Coon",
    "Ragdoll",
    "Bengal",
    "Sphynx",
    "American Shorthair",
    "Domestic Long Hair",
    "Scottish Fold",
    "Munchkin",
    "Burmese",
]
DOG_BREED_W = np.array(
    [
        0.46,
        0.09,
        0.08,
        0.07,
        0.05,
        0.05,
        0.03,
        0.04,
        0.03,
        0.035,
        0.02,
        0.02,
        0.01,
        0.01,
        0.015,
    ]
)
CAT_BREED_W = np.array(
    [
        0.58,
        0.10,
        0.06,
        0.05,
        0.04,
        0.03,
        0.03,
        0.02,
        0.01,
        0.02,
        0.03,
        0.015,
        0.01,
        0.015,
    ]
)

PET_NAMES = [
    "Luna",
    "Milo",
    "Oreo",
    "Bella",
    "Coco",
    "Simba",
    "Mochi",
    "Rocky",
    "Daisy",
    "Tigger",
    "Chloe",
    "Max",
    "Lucy",
    "Bobby",
    "Kitty",
    "Tompok",
    "Comel",
    "Putih",
    "Hitam",
    "Brownie",
    "Cookie",
    "Peanut",
    "Ziggy",
    "Nala",
    "Ollie",
    "Sushi",
    "Boba",
    "Tofu",
    "Mango",
    "Cempaka",
    "Ginger",
    "Salem",
    "Pepper",
    "Loki",
    "Waffles",
    "Pumpkin",
    "Clover",
    "Hazel",
    "Misty",
    "Zorro",
    "Snowy",
    "Pebble",
    "Butters",
    "Jelly",
    "Kopi",
    "Teh",
    "Roti",
    "Biskut",
    "Kacang",
    "Manis",
    "Soya",
    "Tiger",
    "Garfield",
    "Mimi",
    "Puteh",
    "Jingga",
    "Kelabu",
    "Bintang",
    "Ribbon",
    "Puff",
]
RESCUE_PREFIX = [
    "Paws & Hearts",
    "Tabby Tales",
    "Second Chance",
    "Little Whiskers",
    "Hope Haven",
    "Bright Paws",
    "Wagging Tails",
    "Meow Mission",
    "Sunshine Shelter",
    "Kind Paws",
    "Riverside Rescue",
    "Good Boy Guild",
    "Catnip Corner",
    "Homeward Bound",
    "Safe Paws",
]
RESCUE_SUFFIX = [
    "Rescue",
    "Shelter",
    "TNR Group",
    "Foster Circle",
    "Animal Aid",
    "Care Collective",
]
PERSON_NAMES = [
    "Nurul H.",
    "Wei Jie",
    "Aisyah R.",
    "Kavitha S.",
    "Faizal M.",
    "Mei Ling",
    "Hafiz A.",
    "Siti Z.",
    "Daniel T.",
    "Priya N.",
    "Amir K.",
    "Joanne L.",
    "Zulhelmi",
    "Sharon O.",
    "Farah D.",
    "Arun P.",
    "Hui Min",
    "Rizal I.",
    "Nadia S.",
    "Jason W.",
]

TARGET_SPEED = np.array([0.255, 0.250, 0.245, 0.120, 0.130])  # AdoptionSpeed 0..4


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))


def _rescuers(rng: np.random.Generator, n: int = 700) -> pd.DataFrame:
    state_idx = rng.choice(len(STATES), size=n, p=STATE_W)
    org_type = rng.choice(["individual", "shelter"], size=n, p=[0.70, 0.30])
    trust = rng.beta(5.0, 3.2, size=n)  # mean ~0.61
    trust = np.clip(trust + np.where(org_type == "shelter", 0.10, 0.0), 0.05, 0.98)
    verified = rng.random(n) < np.where(
        org_type == "shelter", 0.92, 0.62 + 0.30 * trust
    )
    joined = np.clip(rng.gamma(3.0, 14.0, size=n), 1, 180).round().astype(int)
    names = []
    for i in range(n):
        if org_type[i] == "shelter":
            names.append(
                f"{RESCUE_PREFIX[i % len(RESCUE_PREFIX)]} {RESCUE_SUFFIX[i % len(RESCUE_SUFFIX)]} {i:03d}"
            )
        else:
            names.append(
                f"{PERSON_NAMES[i % len(PERSON_NAMES)]} ({STATES[state_idx[i]]}) #{i:03d}"
            )
    return pd.DataFrame(
        {
            "rescuer_id": [f"R{i:04d}" for i in range(n)],
            "rescuer_name": names,
            "org_type": org_type,
            "state": [STATES[i] for i in state_idx],
            "trust_score": trust.round(4),
            "verified": verified.astype(int),
            "joined_months": joined,
            "response_rate": np.clip(
                trust * 0.7 + rng.beta(4, 2, size=n) * 0.3, 0.1, 0.99
            ).round(3),
        }
    )


def _pet_names(rng: np.random.Generator, n: int) -> np.ndarray:
    return np.array(PET_NAMES)[rng.integers(0, len(PET_NAMES), n)]


def _make_description(
    rng, name, species, breed, age, health, vacc, deworm, steril, q: float, city: str
) -> str:
    """Template-based listing text whose richness depends on latent quality q."""
    is_cat = species == 2
    kind = "cat" if is_cat else "dog"
    p_detail = float(_sigmoid(1.25 * q + 0.25))
    parts = []
    openers = [
        f"Meet {name}, a sweet {breed} {kind} looking for a loving home in {city}.",
        f"{name} is a {age_txt(age)} {breed} {kind} who needs a second chance.",
        f"Say hello to {name}! This adorable {breed} is ready for a family of their own.",
    ]
    parts.append(
        openers[int(rng.integers(0, len(openers)))]
        if rng.random() < 0.35 + 0.6 * p_detail
        else f"{name} needs a home."
    )
    if rng.random() < p_detail:
        vt = {1: "vaccinated", 2: "not yet vaccinated", 3: "vaccination status unsure"}[
            int(vacc)
        ]
        dt = {1: "dewormed", 2: "not dewormed", 3: "deworming unsure"}[int(deworm)]
        st = {1: "sterilised", 2: "not sterilised", 3: "sterilisation unsure"}[
            int(steril)
        ]
        parts.append(f"{name} is {vt}, {dt} and {st}.")
    if int(health) == 3:
        parts.append(
            "Urgent: needs ongoing veterinary treatment and daily medication, please help."
        )
    elif int(health) == 2:
        parts.append("Recovering from a minor injury and responding well to care.")
    if rng.random() < p_detail:
        traits = [
            "affectionate",
            "playful",
            "gentle",
            "curious",
            "loyal",
            "calm",
            "friendly",
        ]
        t1, t2 = rng.choice(traits, size=2, replace=False)
        parts.append(
            f"{name} is very {t1} and {t2}, and gets along well with children and other pets."
        )
    if is_cat and rng.random() < p_detail * 0.8:
        parts.append("Litter trained and indoor litter habits are already established.")
    if rng.random() < p_detail * 0.7:
        parts.append(
            "Adoption fee covers initial vaccinations and a basic health check."
        )
    if rng.random() < p_detail:
        parts.append(
            f"Interested adopters can DM us to arrange a meet-and-greet in {city}."
        )
    if rng.random() < 0.35 - 0.2 * p_detail:
        parts.append(
            rng.choice(
                [
                    "Please adopt.",
                    "Very cute and manja.",
                    "Good with family.",
                    "Come and see!",
                ]
            )
        )
    return " ".join(parts)


def age_txt(age_months: int) -> str:
    if age_months < 1:
        return "newborn"
    if age_months < 6:
        return f"{age_months}-month-old"
    if age_months < 24:
        return f"{age_months // 12} year old"
    return f"{age_months // 12} years old"


def generate_rescuers_and_pets(
    seed: int = SEED, n_pets: int = 9000, n_rescuers: int = 700
):
    rng = np.random.default_rng(seed)
    rescuers = _rescuers(rng, n_rescuers)
    n = n_pets

    # Rescuer assignment with heavy-tail volume (a few shelters list many animals)
    w = rng.pareto(1.5, size=n_rescuers) + 1.0
    w = w / w.sum()
    r_idx = rng.choice(n_rescuers, size=n, p=w)
    r = rescuers.iloc[r_idx].reset_index(drop=True)
    r_trust = r["trust_score"].to_numpy()
    r_trust_z = (r_trust - r_trust.mean()) / r_trust.std()
    r_state = r["state"].to_numpy()

    species = rng.choice([1, 2], size=n, p=[0.36, 0.64])  # 1 dog, 2 cat
    u = rng.random(n)
    age = np.where(
        u < 0.20,
        rng.integers(0, 4, n),
        np.where(
            u < 0.58,
            rng.integers(4, 13, n),
            np.where(
                u < 0.82,
                rng.integers(13, 37, n),
                np.where(u < 0.94, rng.integers(37, 85, n), rng.integers(85, 241, n)),
            ),
        ),
    )
    names = _pet_names(rng, n)

    breed = np.empty(n, dtype=object)
    dog_mask = species == 1
    breed[dog_mask] = rng.choice(
        DOG_BREEDS, size=dog_mask.sum(), p=DOG_BREED_W / DOG_BREED_W.sum()
    )
    breed[~dog_mask] = rng.choice(
        CAT_BREEDS, size=(~dog_mask).sum(), p=CAT_BREED_W / CAT_BREED_W.sum()
    )
    mixed = ((breed == "Mixed Breed") | (breed == "Domestic Short Hair")).astype(int)

    gender = rng.choice([1, 2, 3], size=n, p=[0.46, 0.44, 0.10])
    color1 = rng.choice([1, 1, 2, 2, 3, 3, 4, 4, 5, 6, 7], size=n)
    color2 = np.where(rng.random(n) < 0.45, rng.choice([0, 5, 2, 3, 7], size=n), 0)
    color3 = np.where(rng.random(n) < 0.10, 0, rng.choice([0, 0, 1, 4], size=n))

    maturity = np.where(
        age < 6,
        1,
        np.where(
            age < 24,
            rng.choice([1, 2, 3], size=n, p=[0.15, 0.55, 0.30]),
            np.where(
                age < 84,
                rng.choice([2, 3], size=n, p=[0.4, 0.6]),
                rng.choice([2, 3, 4], size=n, p=[0.1, 0.5, 0.4]),
            ),
        ),
    )
    fur = rng.choice([1, 2, 3], size=n, p=[0.62, 0.24, 0.14])

    # Health / preventive care depend on rescuer quality (realistic confounding)
    q_rescue = r_trust_z
    p_health = _sigmoid(
        np.array([1.05, -0.15, -1.75, -0.85])[None, :]
        + 0.45 * q_rescue[:, None] * np.array([1.0, 0.4, -0.2, 0.0])[None, :]
    )
    p_health = p_health / p_health.sum(axis=1, keepdims=True)
    u_h = rng.random(n)
    health = np.array([1, 2, 3, 4])[
        (u_h[:, None] > np.cumsum(p_health, axis=1)).sum(axis=1).clip(0, 3)
    ]

    def _care(prob_yes_base: float, slope: float = 1.4):
        py = _sigmoid(prob_yes_base + slope * q_rescue + rng.normal(0, 0.5, n))
        pu = 0.06
        pn = np.clip(1 - py - pu, 0.01, 0.95)
        s = py + pn + pu
        c = np.cumsum(np.stack([py / s, pn / s, np.full(n, pu / s)], axis=1), axis=1)
        return np.array([1, 2, 3])[(rng.random(n)[:, None] > c).sum(axis=1).clip(0, 2)]

    vaccinated = _care(0.35)
    dewormed = _care(0.45)
    sterilized = _care(-0.15)
    quantity = rng.choice([1, 2, 3, 4, 5], size=n, p=[0.70, 0.18, 0.07, 0.03, 0.02])
    fee = np.where(
        rng.random(n) < 0.62,
        0,
        (np.round(rng.lognormal(4.3, 0.55, n) / 10) * 10).clip(10, 450),
    ).astype(int)
    video_amt = rng.choice([0, 1, 2, 3], size=n, p=[0.82, 0.13, 0.04, 0.01])
    photo_amt = np.clip(np.round(rng.lognormal(np.log(3.6), 0.55, n)), 1, 15).astype(
        int
    )

    state = r_state.copy()
    flip = rng.random(n) < 0.07
    state[flip] = rng.choice(STATES, size=flip.sum(), p=STATE_W)

    # Latent quality of the listing
    q = 0.55 * r_trust_z + rng.normal(0, 0.85, n)
    descriptions = [
        _make_description(
            rng,
            names[i],
            int(species[i]),
            str(breed[i]),
            int(age[i]),
            int(health[i]),
            int(vaccinated[i]),
            int(dewormed[i]),
            int(sterilized[i]),
            float(q[i]),
            str(state[i]),
        )
        for i in range(n)
    ]

    # ---------------- Adoption-speed DGP ----------------
    health_eff = np.array([-0.55, 0.38, 1.00, 0.22])[health - 1]
    vacc_eff = np.array([-0.40, 0.20, 0.06])[vaccinated - 1]
    dew_eff = np.array([-0.20, 0.13, 0.04])[dewormed - 1]
    ster_eff = np.array([-0.28, 0.12, 0.06])[sterilized - 1]
    age_eff = np.where(
        age <= 3,
        -0.32,
        np.where(
            age <= 12, -0.14, np.where(age <= 36, 0.0, np.where(age <= 84, 0.26, 0.58))
        ),
    )
    fee_eff = 0.0011 * fee - 0.10
    photo_eff = -0.085 * np.minimum(photo_amt, 10) + 0.20
    video_eff = -0.13 * np.minimum(video_amt, 2)
    species_eff = np.where(species == 2, 0.04, 0.0)
    gender_eff = np.where(gender == 3, 0.08, 0.0)
    state_eff = np.array([STATE_SPEED[s] for s in state])
    trend = -0.10 * (rng.random(n) - 0.5)

    raw_effect = (
        health_eff
        + vacc_eff
        + dew_eff
        + ster_eff
        + age_eff
        + fee_eff
        + photo_eff
        + video_eff
        + species_eff
        + gender_eff
        + state_eff
        + trend
        - 0.50 * q
        + 0.30 * r_trust_z
    )
    z_effect = (raw_effect - raw_effect.mean()) / raw_effect.std()

    # Thresholds from the marginal distribution of 0.65*z + Logistic(0, 0.55)
    sim = 0.65 * rng.normal(0, 1, 400000) + rng.logistic(0, 0.55, 400000)
    thresholds = np.quantile(sim, np.cumsum(TARGET_SPEED)[:-1])
    noise = rng.logistic(0, 0.55, n)
    latent = 0.65 * z_effect + noise
    adoption_speed = np.searchsorted(thresholds, latent).astype(int)
    # stalled probability under the DGP (used only as an internal variable)
    t_stall = thresholds[2]
    p_stall_true = 1.0 / (1.0 + np.exp((t_stall - 0.65 * z_effect) / 0.55))

    days_map = {0: 0}
    days = np.empty(n, dtype=int)
    speed_days = (
        rng.integers(2, 8, n),
        rng.integers(8, 31, n),
        rng.integers(31, 100, n),
        np.full(n, 100),
    )
    days[adoption_speed == 0] = 0
    days[adoption_speed == 1] = speed_days[0][adoption_speed == 1]
    days[adoption_speed == 2] = speed_days[1][adoption_speed == 2]
    days[adoption_speed == 3] = speed_days[2][adoption_speed == 3]
    days[adoption_speed == 4] = 100  # right-censored at 100 days

    pets = pd.DataFrame(
        {
            "pet_id": [f"PF{i:05d}" for i in range(1, n + 1)],
            "pet_name": names,
            "Type": species,
            "Age": age,
            "Breed1": breed,
            "Breed2": np.where(rng.random(n) < 0.12, "Mixed Breed", "Unknown"),
            "Gender": gender,
            "Color1": color1,
            "Color2": color2,
            "Color3": color3,
            "MaturitySize": maturity,
            "FurLength": fur,
            "Vaccinated": vaccinated,
            "Dewormed": dewormed,
            "Sterilized": sterilized,
            "Health": health,
            "Quantity": quantity,
            "Fee": fee,
            "State": state,
            "RescuerID": r["rescuer_id"].to_numpy(),
            "VideoAmt": video_amt,
            "PhotoAmt": photo_amt,
            "Description": descriptions,
            "AdoptionSpeed": adoption_speed,
            "days_to_adoption": days,
            "listed_week": rng.integers(0, 52, n),
        }
    )
    internal = pd.DataFrame(
        {
            "pet_id": pets["pet_id"],
            "rescuer_id": pets["RescuerID"],
            "desc_quality_z": q,
            "rescuer_quality_z": r_trust_z,
            "p_stall_true": p_stall_true,
            "z_adoption_slow": z_effect,
        }
    )
    return rescuers, pets, internal


def generate_campaigns(
    rescuers: pd.DataFrame,
    pets: pd.DataFrame,
    internal: pd.DataFrame,
    seed: int = SEED + 1,
    n: int = 2900,
):
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(pets), size=n, replace=False)
    p = pets.iloc[idx].reset_index(drop=True)
    it = internal.iloc[idx].reset_index(drop=True)
    rmap = rescuers.set_index("rescuer_id")

    trust = rmap.loc[p["RescuerID"], "trust_score"].to_numpy()
    q = it["desc_quality_z"].to_numpy()
    z_urg = (it["p_stall_true"].to_numpy() - it["p_stall_true"].mean()) / it[
        "p_stall_true"
    ].std()
    photos = p["PhotoAmt"].to_numpy()
    state = p["State"].to_numpy()
    state_demand = np.array([STATE_DEMAND[s] for s in state])

    sponsor = rng.choice([0.0, 0.5, 1.0], size=n, p=[0.40, 0.25, 0.35])
    duration = rng.choice(
        [14, 21, 30, 45, 60], size=n, p=[0.15, 0.15, 0.35, 0.20, 0.15]
    )
    health = p["Health"].to_numpy()

    log_demand = (
        5.25
        + 0.55 * q
        + 0.34 * z_urg
        + 1.00 * (trust - 0.5)
        + 0.34 * sponsor
        + 0.45 * (np.log(photos) - np.log(4.0))
        + 0.45 * state_demand
        + 0.18 * (duration / 30.0 - 1.0)
        + 0.22 * (health == 3)
        + rng.normal(0, 0.42, n)
    )
    demand = np.exp(log_demand)

    # Rescuer's requested goal: around their genuine need (noisy multiple of latent demand)
    need = np.clip(
        np.round(demand * np.exp(rng.normal(-0.02, 0.42, n)) / 10) * 10, 80, 5000
    )
    goal = need.astype(float)

    fully_funded = (demand >= goal).astype(int)
    committed = np.where(
        fully_funded == 1, goal, np.minimum(goal, np.round(demand / 5) * 5)
    )
    days_to_fund = np.where(
        fully_funded == 1,
        np.clip(
            np.round(duration * (goal / np.maximum(demand, 1)) ** 0.7), 2, duration
        ),
        duration,
    )
    released = np.where(fully_funded == 1, goal, 0.0)

    camp = pd.DataFrame(
        {
            "campaign_id": [f"HC{i:05d}" for i in range(1, n + 1)],
            "pet_id": p["pet_id"],
            "rescuer_id": p["RescuerID"],
            "goal_myr": goal.astype(int),
            "duration_days": duration.astype(int),
            "sponsor_match": sponsor,
            "photos": photos.astype(int),
            "raised_myr": committed.astype(int),
            "fully_funded": fully_funded,
            "days_to_fund": days_to_fund.astype(int),
            "funds_released_myr": released.astype(int),
            "started_week": rng.integers(0, 52, n),
        }
    )
    internal_c = pd.DataFrame(
        {
            "campaign_id": camp["campaign_id"],
            "latent_demand_myr": demand.round(2),
            "counterfactual_need_myr": need.astype(float),
        }
    )
    return camp, internal_c


def generate_donors_and_exposures(
    pets: pd.DataFrame,
    rescuers: pd.DataFrame,
    camp: pd.DataFrame,
    seed: int = SEED + 2,
    n_donors: int = 600,
    n_exp: int = 14000,
):
    rng = np.random.default_rng(seed)
    segments = [
        "Cat Lover",
        "Dog Lover",
        "Young Professional",
        "Student",
        "Corporate Micro-Sponsor",
        "Empathetic Regular",
    ]
    seg_p = [0.20, 0.14, 0.18, 0.14, 0.10, 0.24]
    seg = rng.choice(segments, size=n_donors, p=seg_p)
    avg_gift = np.select(
        [
            seg == "Cat Lover",
            seg == "Dog Lover",
            seg == "Young Professional",
            seg == "Student",
            seg == "Corporate Micro-Sponsor",
            seg == "Empathetic Regular",
        ],
        [
            rng.lognormal(3.0, 0.45, n_donors),
            rng.lognormal(3.1, 0.45, n_donors),
            rng.lognormal(3.3, 0.40, n_donors),
            rng.lognormal(2.5, 0.35, n_donors),
            rng.lognormal(4.0, 0.45, n_donors),
            rng.lognormal(2.9, 0.40, n_donors),
        ],
    )  # median RM 20–55
    avg_gift = np.clip(avg_gift, 5, 300)
    pref_species = np.where(
        seg == "Cat Lover",
        2,
        np.where(seg == "Dog Lover", 1, rng.choice([1, 2], size=n_donors)),
    )
    pref_state = np.where(
        rng.random(n_donors) < 0.7, rng.choice(STATES, size=n_donors, p=STATE_W), "Any"
    )
    engagement = rng.beta(2.2, 2.2, size=n_donors)
    monthly = (rng.random(n_donors) < 0.30 + 0.3 * engagement).astype(int)
    recency = rng.integers(1, 120, n_donors)
    donor_names = [f"Donor {i:03d}" for i in range(n_donors)]
    donors = pd.DataFrame(
        {
            "donor_id": [f"D{i:04d}" for i in range(n_donors)],
            "donor_name": donor_names,
            "segment": seg,
            "avg_gift_myr": avg_gift.round(2),
            "pref_species": pref_species,
            "pref_state": pref_state,
            "engagement": engagement.round(3),
            "recurring": monthly,
            "recency_days": recency,
        }
    )

    # exposures: random donor x random historical campaign
    d_idx = rng.integers(0, n_donors, n_exp)
    c_idx = rng.integers(0, len(camp), n_exp)
    d = donors.iloc[d_idx].reset_index(drop=True)
    c = camp.iloc[c_idx].reset_index(drop=True)
    pet = pets.set_index("pet_id").loc[c["pet_id"]].reset_index()
    r = rescuers.set_index("rescuer_id")
    trust = r.loc[c["rescuer_id"], "trust_score"].to_numpy()

    species_match = (d["pref_species"].to_numpy() == pet["Type"].to_numpy()).astype(int)
    state_match = (d["pref_state"].to_numpy() == pet["State"].to_numpy()).astype(int)
    seg_urge = np.select(
        [
            d["segment"] == "Empathetic Regular",
            d["segment"] == "Corporate Micro-Sponsor",
            d["segment"] == "Student",
        ],
        [0.35, 0.15, -0.25],
        default=0.0,
    )
    progress = c["raised_myr"].to_numpy() / np.maximum(c["goal_myr"].to_numpy(), 1)
    comp = (c["fully_funded"].to_numpy() == 0).astype(
        int
    )  # completing an open campaign feels impactful

    logit = (
        -3.95
        + 0.75 * species_match
        + 0.30 * state_match
        + 1.9 * seg_urge
        + 1.2 * (d["engagement"].to_numpy() - 0.5)
        + 0.55 * c["sponsor_match"].to_numpy()
        + 0.50 * comp
        + 0.35 * progress
        + 0.55 * (trust - 0.5)
        + 0.25 * (d["recurring"].to_numpy() == 1)
        - 0.006 * np.minimum(d["recency_days"].to_numpy(), 120)
        + 0.30 * (c["duration_days"].to_numpy() <= 30)
        + rng.normal(0, 0.35, n_exp)
    )
    p_donate = _sigmoid(logit)
    donated = (rng.random(n_exp) < p_donate).astype(int)
    gift_mult = (
        np.exp(rng.normal(0, 0.28, n_exp))
        * (1 + 0.30 * species_match)
        * (1 + 0.20 * c["sponsor_match"].to_numpy())
        * np.where(d["segment"].to_numpy() == "Empathetic Regular", 1.15, 1.0)
    )
    amount = np.clip(np.round(d["avg_gift_myr"].to_numpy() * gift_mult / 5) * 5, 5, 500)
    amount = np.where(donated == 1, amount, 0.0)

    exp = pd.DataFrame(
        {
            "donor_id": d["donor_id"],
            "campaign_id": c["campaign_id"],
            "pet_id": c["pet_id"],
            "donated": donated,
            "amount_myr": amount,
            "p_donate_true": p_donate.round(4),
        }
    )
    return donors, exp, pet, {"trust": trust}


def generate_fraud(n: int = 4000, seed: int = SEED + 3):
    rng = np.random.default_rng(seed)
    account_age = np.clip(rng.gamma(2.0, 140.0, n), 0, 2000)
    campaigns_30d = np.clip(
        rng.poisson(0.9 + 2.5 * (account_age < 14) + 0.8 * (account_age < 3), n), 0, 25
    )
    phone_verified = (
        rng.random(n) < np.clip(0.92 - 0.35 * (account_age < 7), 0.3, 0.99)
    ).astype(int)
    id_verified = (
        rng.random(n) < np.clip(0.80 - 0.45 * (account_age < 14), 0.1, 0.98)
    ).astype(int)
    bank_change_days = np.where(rng.random(n) < 0.35, rng.integers(0, 400, n), 999)
    goal = np.clip(np.round(rng.lognormal(5.7, 0.7, n) / 10) * 10, 80, 9000)
    photo_count = np.clip(rng.poisson(3.2, n), 0, 15)
    photo_reuse = np.clip(
        rng.beta(1.0, 8.0, n)
        + np.where(rng.random(n) < 0.10, rng.uniform(0.4, 0.9, n), 0),
        0,
        1,
    )
    desc_reuse = np.clip(
        rng.beta(1.0, 9.0, n)
        + np.where(rng.random(n) < 0.12, rng.uniform(0.4, 0.95, n), 0),
        0,
        1,
    )
    donor_velocity_1h = np.clip(
        rng.poisson(np.exp(0.2 + 0.9 * (account_age > 30)) * 0.7, n), 0, 80
    )
    unique_ip_ratio = np.clip(
        rng.beta(6, 1.6, n) - np.where(rng.random(n) < 0.15, 0.25, 0), 0.05, 1
    )
    mismatch = np.clip(
        rng.beta(1.5, 7, n) + np.where(rng.random(n) < 0.10, 0.35, 0), 0, 1
    )
    urgency_words = np.clip(
        rng.beta(1.6, 4.0, n) + np.where(rng.random(n) < 0.08, 0.3, 0), 0, 1
    )
    contact_ok = (rng.random(n) < 0.94).astype(int)
    prior_flags = rng.poisson(0.12, n)

    logit = (
        -1.30
        + 1.50 * (account_age < 14)
        + 1.20 * (account_age < 3)
        - 1.40 * phone_verified
        - 1.30 * id_verified
        + 1.00 * (bank_change_days < 7)
        + 0.50 * (bank_change_days < 30)
        + 0.00025 * goal
        + 3.20 * photo_reuse
        + 3.00 * desc_reuse
        + 1.20 * (photo_count == 0)
        + 1.30 * (campaigns_30d >= 4)
        + 0.060 * donor_velocity_1h
        - 2.00 * unique_ip_ratio
        + 2.40 * mismatch
        + 1.50 * urgency_words * (photo_reuse > 0.3)
        + 1.00 * prior_flags
        - 0.80 * contact_ok
        + rng.normal(0, 0.25, n)
    )
    p = _sigmoid(logit)
    fraud = (rng.random(n) < p).astype(int)
    cat = rng.choice(["dog", "cat"], size=n, p=[0.38, 0.62])
    df = pd.DataFrame(
        {
            "application_id": [f"FA{i:05d}" for i in range(1, n + 1)],
            "account_age_days": np.round(account_age, 1),
            "campaigns_last_30d": campaigns_30d,
            "phone_verified": phone_verified,
            "id_verified": id_verified,
            "bank_change_days": bank_change_days,
            "goal_myr": goal,
            "photo_count": photo_count,
            "photo_reuse_sim": photo_reuse.round(3),
            "desc_reuse_sim": desc_reuse.round(3),
            "donor_velocity_1h": donor_velocity_1h,
            "unique_ip_ratio": unique_ip_ratio.round(3),
            "identity_mismatch": mismatch.round(3),
            "urgency_words": urgency_words.round(3),
            "contact_plausible": contact_ok,
            "prior_flags": prior_flags,
            "species": cat,
            "fraud": fraud,
            "p_fraud_true": p.round(4),
        }
    )
    return df


def generate_all(force: bool = False, seed: int = SEED) -> dict[str, pd.DataFrame]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    paths = {
        k: DATA_DIR / f"{k}.csv"
        for k in [
            "rescuers",
            "pets",
            "pets_internal",
            "campaigns",
            "campaigns_internal",
            "donors",
            "donor_exposures",
            "fraud_applications",
        ]
    }
    if all(p.exists() for p in paths.values()) and not force:
        return {k: pd.read_csv(p) for k, p in paths.items()}

    rescuers, pets, pets_internal = generate_rescuers_and_pets(seed)
    campaigns, campaigns_internal = generate_campaigns(
        rescuers, pets, pets_internal, seed + 1
    )
    donors, exposures, _, _ = generate_donors_and_exposures(
        pets, rescuers, campaigns, seed + 2
    )
    fraud = generate_fraud(5000, seed + 3)

    tables = {
        "rescuers": rescuers,
        "pets": pets,
        "pets_internal": pets_internal,
        "campaigns": campaigns,
        "campaigns_internal": campaigns_internal,
        "donors": donors,
        "donor_exposures": exposures,
        "fraud_applications": fraud,
    }
    for k, df in tables.items():
        df.to_csv(paths[k], index=False)
    return tables


if __name__ == "__main__":
    t = generate_all(force=True)
    for k, v in t.items():
        print(f"{k:22s} {v.shape}")
    p = t["pets"]
    print(
        "\nAdoptionSpeed distribution:\n",
        p["AdoptionSpeed"].value_counts(normalize=True).sort_index().round(3),
    )
    print("\nSpecies:\n", p["Type"].value_counts(normalize=True))
    print(
        "\nCampaign full-funding rate:", round(t["campaigns"]["fully_funded"].mean(), 3)
    )
    print("Fraud rate:", round(t["fraud_applications"]["fraud"].mean(), 3))
    print("Donate rate:", round(t["donor_exposures"]["donated"].mean(), 3))

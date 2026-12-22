# PawPulse

**AI-guided micro-fundraising for PetFinder.my rescuers, shelters and animal welfare communities.**

PawPulse is a complete, working web application built for the Kaggle **PetFinder.my — AI Fur Good** hackathon. It turns every rescued pet into an all-or-nothing digital *Rescue Mission*. Four classical, CPU-only machine-learning models decide **who needs help most**, **how much to ask for**, **who to ask**, and **who to block**:

| Model | Question | Where it runs in the app |
|---|---|---|
| **Stall / urgency** (LightGBM + text SVD) | Will this pet wait more than 30 days for adoption? | Discover feed ranking, priority reasons, FurKeep routing |
| **Funding + goal optimizer** (0.5 logistic + 0.5 LightGBM) | What goal maximises expected released funds at P(funded) ≥ 0.55? | Rescuer Studio goal curve and counterfactual suggestions |
| **Donor propensity + amount** (0.55 logistic + 0.45 LightGBM + regressor) | Which missions will this donor complete, and how much? | Your AI donor digest, A/B simulation |
| **Fraud Shield** (0.9 × supervised ensemble + 0.1 × Isolation Forest + 11 rules) | Is this rescuer application fraudulent? | Studio pre-check, Ops review queue, donation risk flags |

> **Data notice.** No competition data is downloaded, stored or redistributed. Every CSV in `data/` is synthetic, generated with fixed seeds by `src/ml/generator.py` and calibrated to *public summary statistics* of PetFinder.my listings. PetFinder.my is never queried live. All money movements are **simulated test-mode hooks** (`sim_*` payment references).

---

## Submission links (PetFinder.my — AI Fur Good, submitted 19 Dec 2026)

| Deliverable | Public link / status |
|---|---|
| **Kaggle writeup (submitted)** | https://www.kaggle.com/competitions/petfinder-ai-fur-good/writeups/new-writeup-1797625797356 |
| **Live app (Render, Docker)** | https://pawpulse-buoz.onrender.com — free tier; first request after idle may cold-start |
| **Demo video (161 s, unlisted)** | https://youtu.be/aT58qapFfuQ |
| **GitHub repository (MIT)** | https://github.com/SantiagoG1309/PawPulse |
| **Kaggle dataset (public)** | https://www.kaggle.com/datasets/keving1309/pawpulse-repo-pack |
| **Kaggle notebook (executed v5, attached to writeup)** | https://www.kaggle.com/code/keving1309/pawpulse-ai-fur-good-modeling-validation — Private pending phone verification; the submitted writeup records Kaggle's notice that the attached notebook becomes public automatically once the competition ends |

Submission evidence and full status: [`docs/SUBMISSION_RECEIPT.md`](docs/SUBMISSION_RECEIPT.md) and [`docs/submission_writeup_submitted.png`](docs/submission_writeup_submitted.png).

---

## Quick start

**Requirements:** Python 3.11+ (developed on 3.14.5), ~2 GB disk, no GPU, no internet needed after install.

### Windows (PowerShell)

```powershell
cd PawPulse
.\start.ps1            # creates .venv, installs requirements, starts http://localhost:8000
.\start.ps1 -ResetDb   # optional: wipe the runtime SQLite world and re-seed it
```

### macOS / Linux

```bash
cd PawPulse
chmod +x start.sh
./start.sh             # creates .venv, installs requirements, starts http://localhost:8000
./start.sh --reset-db  # optional clean world
```

### Manual

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.backend.main:app --host 127.0.0.1 --port 8000
```

Open **http://localhost:8000** (use `localhost`, not `127.0.0.1`, if you rely on browser local storage). The SQLite world self-seeds on first start: 140 Rescue Missions (70 open, 70 funded), 3 community challenges, 20 pending Fraud Shield applications, 600 donor personas, seeded ledger and simulated payouts.

### Docker

```bash
docker compose up --build
# or
docker build -t pawpulse:local . && docker run --rm -p 8000:8000 pawpulse:local
```

`/health` returns `{"status":"ok","service":"pawpulse"}` for container health checks.

### Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `PAWPULSE_DB_PATH` | `data/pawpulse.db` | SQLite runtime database |
| `PAWPULSE_MIN_DWELL_MS` | `900` | Minimum ms between issuing and submitting a form nonce |
| `PAWPULSE_SKIP_SEED` | `0` | Set to `1` to skip auto-seeding (tests use it) |
| `PAWPULSE_ADMIN_KEY` | unset | If set, `/api/admin/*` requires header `X-Admin-Key` |
| `PAWPULSE_SECRET` | random per process | HMAC key for nonce tokens |

---

## Product tour

| Tab | What you can do |
|---|---|
| **Discover** | AI-ranked open missions with readable urgency reasons; **Your AI donor digest** (pick a donor persona to see their top-3 missions and expected gift); search/status/species/state filters; load more; mission detail modal; **Donate** with amount, simulated FPX/card/e-wallet, optional 2% top-up, simulated receipt, idempotent retries. |
| **Rescuer Studio** | Three presets (**Real rescue (verified)**, **New rescuer (unverified)**, **Red-flag test**) or your own inputs. **Analyze with AI** returns AI goal, P(funded) vs requested goal, funding curve, counterfactual boosters, and a Fraud Shield risk score with triggered rules. **Publish mission** goes live immediately on `allow`, to the Ops queue on `review`, or stays blocked on `block`. |
| **Community** | Three verified challenges (`CH-SHARE` 50 pts, `CH-STORY` 80 pts with ≥140-character original story, `CH-MATCH` 120 pts), leaderboard, recent actions, and a visible layered bot filter (nonce, dwell time, honeypot, rate limits, spam links/phone/repetition/character-diversity checks, duplicate fingerprinting, per-day duplicate actions). |
| **FurKeep** | RM 5/month premium plan: RM 3 (60%) to the rescue pool routed by urgency to the most urgent open mission, RM 2 (40%) to platform operations. Simulated payment, live allocation receipt, subscriber stats. |
| **Ops & Impact** | Metric tiles; double-entry-style ledger buckets (escrow, platform, rescue_pool, sponsor_pool, rescuer_payouts, refunds); simulated rescuer payouts with 5% success fee; Fraud Shield queue with approve/reject; flagged donation review with approve/reject; settled expired missions with automatic refunds; model performance; telemetry; live **unit economics calculator** with editable assumptions and Monte Carlo summary. |

### Try the 60-second demo path

1. **Discover** → choose a donor in the digest → **Donate** RM 50 to a featured open mission.
2. **Rescuer Studio** → *Real rescue (verified)* → **Analyze with AI** → **Publish mission**.
3. **Rescuer Studio** → *Red-flag test* → **Analyze with AI** → see **BLOCK & ESCALATE** with rules.
4. **Community** → submit a story challenge.
5. **FurKeep** → subscribe (RM 5 simulated) → see RM 3 routed to an open mission.
6. **Ops & Impact** → approve a flagged donation (try donating RM 1,500 first to create one) → review the ledger → scroll to the live unit economics.

A timed, word-for-word narration for a ≤180 s demo video is in [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md).

---

## Model results

All metrics are written to `artifacts/metrics.json` by `python -m src.ml.train_all --force-data` (CPU only, ~128 s) and reproduced in [`notebooks/01_modeling_and_validation.ipynb`](notebooks/01_modeling_and_validation.ipynb).

### 1. Stall / urgency — target `AdoptionSpeed ≥ 3`, n = 9,000

| Model | ROC-AUC | PR-AUC | Brier | ECE (10-bin) |
|---|---|---|---|---|
| Heuristic rules | 0.7356 | 0.4884 | 0.2051 | 0.2050 |
| Logistic regression | 0.7437 | 0.5049 | 0.1610 | 0.0187 |
| LightGBM (tabular only) | 0.7478 | 0.5121 | 0.1591 | 0.0119 |
| **LightGBM + text SVD (main)** | **0.7466** | **0.5106** | **0.1595** | **0.0084** |
| **Temporal holdout** (last 20% of weeks) | **0.7606** | **0.5323** | 0.1640 | 0.0253 |

Validation: 5-fold `StratifiedGroupKFold` grouped by `rescuer_id` (no rescuer spans train/validation); TF-IDF + SVD fitted inside each fold; chronological holdout for drift.

### 2. Funding + goal optimizer — target fully funded, n = 2,900 (49.6% positive)

| Model | ROC-AUC | PR-AUC | Brier | ECE |
|---|---|---|---|---|
| Logistic baseline | 0.7787 | 0.7579 | 0.1914 | — |
| LightGBM only | 0.7640 | 0.7470 | 0.1988 | — |
| **Hybrid 0.5 logistic + 0.5 LightGBM (main)** | **0.7790** | **0.7624** | **0.1912** | **0.0234** |

**Counterfactual goal policy** (764 held-out rescuer-group contexts, 99 candidate goals per context, P(funded) floor 0.55):

| Policy | Mean released funds / campaign | Fully funded | Median goal |
|---|---|---|---|
| Rescuer-requested goal | RM 120.85 | 48.17% | RM 250 |
| Heuristic goal | RM 131.28 | 48.04% | RM 300 |
| **PawPulse AI goal** | **RM 147.71** | **58.25%** | RM 250 |
| Oracle upper bound | RM 305.04 | 89.79% | RM 250 |

- Uplift vs request: **+RM 26.86/campaign (+22.2%)**, bootstrap 95% CI **RM 12.77–40.98**.
- Monte Carlo, 1,000 campaigns/month, 2,000 sims: **RM 147,709** vs **RM 120,851** baseline; median extra RM 20,530 (95% CI RM 9,730–30,960); P(AI wins) = 100%.

### 3. Donor propensity + amount — target exposure donated, n = 14,000 (9.11% positive)

| Model | ROC-AUC | PR-AUC | Brier | ECE |
|---|---|---|---|---|
| Logistic baseline | 0.6946 | 0.1882 | — | — |
| LightGBM only | 0.6873 | 0.1837 | — | — |
| **Hybrid 0.55 logistic + 0.45 LightGBM (main)** | **0.6937** | **0.1885** | **0.0791** | — |

- Top-decile precision 0.2314 vs 0.2286 baseline (honest: propensity ranking adds little over logistic discrimination).
- Top-3 digest ranking: **hit rate 0.5069 / nDCG@3 0.2611** vs popularity 0.3136 / 0.1375 and logistic 0.4872 / 0.2518.
- Gift-amount regressor MAE on donors **RM 10.42** vs naive RM 21.72 (mean gift RM 41.43).
- **Donor A/B simulation** (600 donors, OOF predictions): expected gift per digest RM 22.29 (AI) vs RM 13.64 (popularity) vs RM 10.68 (random), **+63.4%**, bootstrap 95% CI per 1,000 donors RM 8,062–9,302; observed OOF gifts RM 24.82 vs RM 12.98 per donor.

### 4. Fraud Shield — target fraudulent application, n = 5,000 (6.68% base rate)

| Model | ROC-AUC | PR-AUC | Brier | ECE |
|---|---|---|---|---|
| Isolation Forest (unsupervised) | 0.7915 | 0.2752 | — | — |
| Logistic baseline | 0.8565 | 0.4342 | — | — |
| LightGBM only | 0.8576 | 0.4074 | — | — |
| Supervised ensemble 0.5/0.5 | 0.8618 | 0.4360 | — | — |
| **Hybrid 0.9 ensemble + 0.1 Isolation Forest (main)** | **0.8549** | **0.4350** | **0.0505** | **0.0421** |

Production thresholds fitted out-of-fold: **review ≥ 0.2731**, **block ≥ 0.5462**. At block: precision 75.0%, recall 17.1%, flag rate 1.52%. Review + block: recall **47.3%** with **7.46%** of applications flagged; top-10% risk captures 53.3% of fraud, top-20% captures 70.7%.

---

## Unit economics (per 1,000 active users / month)

Every figure below comes from `GET /api/admin/economics?active_users=1000` / `src/ml/economics.py` and is recomputed live in **Ops & Impact**.

| Line | MYR / month |
|---|---:|
| Gross donation intent (227.8 gifts × RM 41.43) | 9,435.68 |
| Refunded: unfunded missions miss deadline (41.8%) | −3,939.40 |
| Released donations (58.25% full-funding rate) | 5,496.29 |
| + FurKeep rescue pool (RM 3 × 50 subscribers) | +150.00 |
| + Sponsor match pass-through (RM 500 × 85%) | +425.00 |
| **Total funds raised for rescues** | **6,071.29** (RM 6.07/user) |
| Platform revenue (5% fee 274.81 + tips 188.71 + FurKeep 100 + sponsor 75) | 638.53 |
| Infrastructure cost (hosting 30, storage 12, notifications 10, T&S 20, inference 0.004) | −72.00 (RM 0.072/user) |
| **Net contribution** | **566.52 (88.7% margin)** |
| No-AI baseline funds raised | 4,545.17 (net 343.97) |

- AI uplift vs baseline: **+RM 951.12/month (+20.9%)** of funds raised.
- Infrastructure = **1.19%** of funds raised; classical CPU inference = **RM 0.004** per 1,000 users/month.
- Cost per active user: RM 0.342 at 100 users → RM 0.072 at 1,000 → RM 0.054 at 10,000–50,000.
- Monte Carlo (1,500 sims at 1,000 users): P(net > 0) = 100%, P(AI uplift > 0) = 100%, P(margin > 80%) = 99.6%; median funds raised ≈ RM 6,000 (5–95% ≈ RM 3,800–8,900).

Payment processing fees are **passed through to the donor** at checkout (RM 1 FPX, RM 1 + 2.9% card in production) and are not a platform cost. All payments and payouts are simulated.

---

## Reproducibility & tests

```bash
# 1. Regenerate synthetic data, retrain all models, rewrite artifacts/metrics.json (~128 s, CPU)
.\.venv\Scripts\python.exe -m src.ml.train_all --force-data

# 2. Run the test suite (48 tests: ML artifacts/economics + API happy paths + adversarial edge cases)
.\.venv\Scripts\python.exe -m pytest -q

# 3. Rebuild and execute the reproducible notebook (22 cells, 7 figures, no errors)
.\.venv\Scripts\python.exe scripts\build_notebook.py
.\.venv\Scripts\python.exe scripts\execute_notebook.py notebooks\01_modeling_and_validation.ipynb
.\.venv\Scripts\python.exe scripts\notebook_to_script.py notebooks\01_modeling_and_validation.ipynb

# 4. Verify writeup word count (target 1,350–1,490; hard limit 1,500)
.\.venv\Scripts\python.exe scripts\verify_writeup.py
```

Train/test split policies, thresholds and metrics live in `src/ml/training.py`, `src/ml/train_all.py` and `artifacts/metrics.json`; the economics and Monte Carlo code is in `src/ml/economics.py`.

---

## Media & demo video

The Kaggle Media Gallery assets are in `media/`:

| Asset | File |
|---|---|
| Cover / thumbnail (1200×630) | `media/cover.png` |
| Kaggle writeup card (560×280, uploaded) | `media/kaggle_card_560x280.png` |
| Discover feed + AI donor digest | `media/01-discover.png`, `media/01b-discover-feed.png` |
| Mission detail modal | `media/01c-mission-modal.png` |
| Rescuer Studio analysis + published | `media/02-studio-analysis.png`, `media/02b-studio-published.png` |
| Fraud Shield red-flag block | `media/03-studio-redflag.png`, `media/03b-studio-blocked.png` |
| Community challenges | `media/04-community.png` |
| FurKeep subscription receipt | `media/05-furkeep.png` |
| Ops, ledger, Fraud Shield queue, unit economics | `media/06-ops-top.png`, `media/06b-ops-economics.png`, `media/06c-ops-fraud-queue.png` |
| **Demo video, 161 s (MP4, H.264/AAC, 1280×720)** | `media/demo-pawpulse.mp4` — uploaded unlisted: https://youtu.be/aT58qapFfuQ |

The demo video walks through the whole product on a fresh database — Discover + donor digest, filters, simulated donation, Studio AI goal optimizer + publish, red-flag Fraud Shield block, verified community story, FurKeep, a held RM 1,500 donation approved in Ops, and the live unit economics — with an expressive neural voice-over (`en-US-AvaMultilingualNeural` via edge-tts). It is uploaded to YouTube as an unlisted video and embedded in the submitted Kaggle writeup Media Gallery. It follows the same beats as [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md), which remains the script for recording a version in your own voice (recommended for the final submission). The Kaggle Media Gallery also carries seven captioned screenshots (`01-discover`, `02-studio-analysis`, `03-studio-redflag`, `04-community`, `05-furkeep`, `01c-mission-modal`, `06b-ops-economics`).

```powershell
# Screenshots + cover (Node + local Chrome + a Playwright install; see PLAYWRIGHT_PKG / CHROME_PATH in the scripts)
node scripts/capture_media.js
node scripts/make_cover.js

# Narrated demo video (fresh world on http://localhost:8000, after .\start.ps1 -ResetDb)
.\.venv\Scripts\python.exe -m pip install edge-tts             # dev-only neural TTS (falls back to Windows SAPI offline)
.\.venv\Scripts\python.exe scripts\synth_demo_voice.py         # neural edge-tts (Ava) -> media/_audio/*.wav
.\.venv\Scripts\python.exe scripts\record_demo.py              # Playwright screen capture + ffmpeg mux -> media/demo-pawpulse.mp4

# Rebuild the copy-ready kaggle_submission/ package
.\.venv\Scripts\python.exe scripts\build_submission_package.py
```

`playwright` and `ffmpeg` are only needed for recording media, not for running the app or tests.

---

## Architecture

```
Browser (vanilla HTML/CSS/JS, no build step)
   │  fetch /api/* with nonce tokens + idempotency keys
   ▼
FastAPI  src/backend/main.py  ──►  services.py  ──►  SQLite (WAL)  data/pawpulse.db
   │                                   │
   │                                   ├─► ledger.py   (escrow / platform / rescue_pool / payouts / refunds)
   │                                   ├─► security.py (nonce HMAC, dwell time, honeypot, rate limits, payment simulator)
   │                                   └─► ModelRegistry (src/ml/registry.py)
   │                                           ├─ stall_lgbm.joblib + text_svd.joblib
   │                                           ├─ funding_clf.joblib   (0.5 logistic + 0.5 LightGBM)
   │                                           ├─ donor_clf.joblib + donor_amount_reg.joblib
   │                                           └─ fraud_clf.joblib + fraud_iforest.joblib + fraud_thresholds.joblib
   └─ static files  app/static/{index.html, styles.css, app-core.js, app-discover.js,
                                app-studio.js, app-community-furkeep.js, app-ops.js, favicon.svg}
```

- **No network at runtime.** System fonts, inline SVG icons, local assets.
- **Thread-safe inference.** Models are loaded once as a singleton; measured latency is tracked and exposed at `/api/admin/telemetry`.
- **Safety.** Parameterised SQL, server-side validation of every field, 64 KiB request cap, per-client/actor rate limits, single-use nonces, honeypot, idempotency conflict detection, optional admin key, `pending_review` holds for risky donations and fraud-flagged missions.
- **Deployment.** Live on Render free Web Service (Docker, commit `9e0201e`, service `srv-dcip1lmtlv9c738ijq6g`): https://pawpulse-buoz.onrender.com. `Dockerfile` (non-root, healthcheck, PORT-aware), `docker-compose.yml` with a named volume, `start.ps1`, `start.sh`. A GitHub Actions cron workflow (`.github/workflows/keepalive.yml`) pings `/health` every 10 minutes to reduce Render free-tier idle spin-down (cold start can take ~50 s).

More detail: [`docs/01_ARCHITECTURE.md`](docs/01_ARCHITECTURE.md).

### API reference

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health`, `/api/health` | Liveness and DB readiness |
| `GET` | `/api/security/nonce?form=donate\|studio\|challenge\|premium` | Issue signed single-use form token |
| `GET` | `/api/overview` | Hero stats and featured mission |
| `GET` | `/api/metrics` | Public validated model metrics |
| `GET` | `/api/feed?status=&species=&state=&q=&sort=&limit=&offset=` | Ranked mission feed (limit capped at 60) |
| `GET` | `/api/missions/{id}` | Mission detail, funding forecast, recent donations, release info |
| `POST` | `/api/studio/analyze` | AI goal optimizer + Fraud Shield pre-check |
| `POST` | `/api/missions` | Publish mission (live / pending_review / blocked) |
| `POST` | `/api/donations` | Simulated donation into escrow (idempotent, risk-flagged) |
| `GET` | `/api/donors`, `/api/donors/{id}/digest` | Donor personas and AI top-3 digest |
| `GET` | `/api/challenges` | Challenges, leaderboard, anti-bot layers |
| `POST` | `/api/challenges/{id}/complete` | Submit share/story action (bot filters) |
| `GET` | `/api/premium/plans` | FurKeep plan, stats, recent subscribers |
| `POST` | `/api/premium/subscribe` | Simulated RM 5 subscription + RM 3 urgency-routed allocation |
| `GET`/`POST` | `/api/admin/*` | Overview, applications & decisions, donations & decisions, ledger, payouts, settle-expired, economics, telemetry (optionally `X-Admin-Key`) |

Errors use `{"detail": "...", "code": "machine_code", "details": {...}}` with 400 invalid JSON, 403 bot checks, 404 not found, 409 state conflicts, 413 payload too large, 422 validation, 429 rate limit (+`Retry-After`).

---

## Project structure

```
PawPulse/
├─ app/static/               Web app (HTML, CSS, 5 vanilla JS modules, SVG favicon)
├─ src/ml/                   Data generator, features, training, registry, economics
├─ src/backend/              FastAPI app, services, DB, ledger, security, config
├─ artifacts/                Trained models, metrics.json, OOF predictions, feature importance
├─ data/                     Synthetic CSV world (no competition data)
├─ notebooks/                01_modeling_and_validation.ipynb (executed) + .py twin
├─ scripts/                  Notebook build/execute/export, writeup verifier, media capture, cover + demo recorder, submission packager
├─ tests/                    48 pytest tests (ML, API happy paths, edge/adversarial cases)
├─ docs/                     Architecture, prize strategy, submission checklist and submission receipt
├─ media/                    Cover image, 560×280 card, screenshots and 161 s demo video (demo-pawpulse.mp4)
├─ kaggle_submission/        Copy-ready submission package and checklist
├─ .github/workflows/        keepalive.yml (pings Render /health every 10 minutes)
├─ WRITEUP.md                1,418-word writeup (verified 1,350–1,490 target; Kaggle editor counts 1,398 words without H1)
├─ DEMO_SCRIPT.md            ≤180 s demo video script
├─ README.md                 This file
├─ Dockerfile, docker-compose.yml, start.ps1, start.sh, requirements.txt
└─ LICENSE                   MIT
```

## License

MIT. See [`LICENSE`](LICENSE).

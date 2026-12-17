# PawPulse: AI-Guided Micro-Fundraising for PetFinder.my Rescuers

## The problem

Malaysian rescuers post hundreds of pets on PetFinder.my with adoption fees that rarely cover vaccination, sterilisation, food and medical bills. PawPulse turns each rescued pet into a digital, all-or-nothing Rescue Mission: donors pledge small amounts, funds are held in escrow, and money is released to the rescuer only if the full goal is reached before the deadline. Everyone else is refunded automatically.

The insight is that rescuers systematically misprice their asks: they request a fixed amount without knowing which goal donors will complete. PawPulse uses four classical, CPU-only machine-learning models to decide who needs help most, how much to ask for, who to ask, and who to block.

## Who pays and how the money flows

- **Donors** pledge RM 5 to RM 2,000 through simulated FPX, card or e-wallet hooks and may add an optional 2% tip; payment-processing fees pass through to the donor.
- **Rescuers** receive 95% of released funds. PawPulse keeps a 5% success fee only on success; unfunded missions refund every pledge.
- **FurKeep**, a RM 5/month premium membership, sends RM 3 (60%) to a rescue pool that the urgency model routes to the most urgent open mission, and RM 2 (40%) to platform operations.
- **Sponsors** commit RM 500 per 1,000 active users monthly for branded mission matching; 85% reaches missions and 15% is a placement fee.
- **PawPulse** earns the success fee, tips, its FurKeep share and sponsor fee. Everything is digital: no merchandise, warehousing or delivery. Payment references start with `sim_` and payouts are labelled `simulated_paid`.

For 1,000 active users per month, 2,500 prompts yield 227.8 donations and RM 9,435.68 of intent. Missions missing their deadline return RM 3,939.40, leaving RM 5,496.29 released. Adding the FurKeep pool (RM 150) and sponsor match (RM 425) raises **RM 6,071.29 for rescues, RM 6.07 per active user**. Platform revenue is RM 638.53 (RM 274.81 fees, RM 188.71 tips, RM 100 FurKeep, RM 75 sponsor). Hosting, storage, notifications and trust and safety cost RM 72.00 plus RM 0.004 of measured inference: **RM 0.072 per active user**. Net contribution is RM 566.52 at an 88.7% margin, with infrastructure at 1.19% of funds raised. A no-AI baseline raises RM 4,545.17 and nets RM 343.97, so AI adds RM 951.12 (+20.9%). Cost falls to RM 0.054 per user at 50,000 users and RM 0.342 at 100. In a 1,500-run Monte Carlo, probability of monthly loss, positive AI uplift and margin above 80% are 0%, 100% and 99.6%.

## The AI core

**1. Stall and urgency model.** For 9,000 synthetic pets calibrated to PetFinder.my summary statistics, the target is adoption taking a month or longer. Features combine listing attributes, health flags, photo/video counts, rescuer trust and TF-IDF plus SVD text features. LightGBM scores ROC-AUC 0.7466, PR-AUC 0.5106, Brier 0.1595 and ECE 0.0084 under five-fold grouped cross-validation by rescuer, beating a heuristic (0.7356) and logistic regression (0.7437). On a chronological holdout of the last 20% of weeks it scores AUC 0.7606 and PR-AUC 0.5323. The score ranks the Discover feed and explains priorities such as ongoing medical care.

**2. Funding model and goal optimizer.** On 2,900 campaigns (49.6% fully funded), a 0.5 logistic and 0.5 LightGBM ensemble reaches ROC-AUC 0.7790, PR-AUC 0.7624, Brier 0.1912 and ECE 0.0234. Studio scans 99 goals from RM 100 to RM 5,000, never offers one with predicted completion below 0.55, and picks the goal maximising expected released funds. Counterfactual hints suggest photos, video, vaccination confirmation or a sponsor match. On 764 held-out rescuer contexts the policy releases RM 147.71 per campaign versus RM 120.85 for requested goals (+RM 26.86, +22.2%, bootstrap 95% CI RM 12.77 to RM 40.98) and lifts full funding from 48.17% to 58.25%, beating a heuristic goal (RM 131.28); an oracle bound (RM 305.04) shows remaining headroom. A 2,000-run Monte Carlo over 1,000 monthly campaigns gives RM 147,709 versus RM 120,851, median extra RM 20,530 (95% CI RM 9,730 to RM 30,960), winning 100% of simulations.

**3. Donor propensity and amount.** From 14,000 donor-campaign exposures (600 personas, 9.11% donate), a 0.55 logistic and 0.45 LightGBM ensemble predicts P(donate) with ROC-AUC 0.6937, PR-AUC 0.1885 and Brier 0.0791, grouped by donor. Expected gift is probability times an ask from a regressor with RM 10.42 MAE on donors versus RM 21.72 naive. Ranking three missions per donor, the hybrid reaches hit rate 0.5069 and nDCG@3 0.2611 against popularity (0.3136 / 0.1375). A paired A/B simulation gives RM 22.29 expected gift per donor versus RM 13.64 for popularity (+63.4%; bootstrap 95% CI RM 8,062 to RM 9,302 per 1,000 donors); realised out-of-fold gifts are RM 24.82 versus RM 12.98.

**4. Fraud Shield.** Across 5,000 applications with a 6.68% fraud base rate, the score is 0.9 times a supervised ensemble (0.5 logistic, 0.5 LightGBM) plus 0.1 times an Isolation Forest percentile, with 11 explainable rules. It reaches PR-AUC 0.4350, ROC-AUC 0.8549, Brier 0.0505 and ECE 0.0421. Out-of-fold thresholds are review at 0.2731 and block at 0.5462. Blocking gives 75.0% precision at 17.1% recall; review plus block catches 47.3% of fraud while flagging 7.46% of applications. The red-flag preset scores 94.4/100 with nine rules and is blocked; the review preset waits in Ops; clean rescuers publish instantly.

## Validation, error analysis and honesty

No model sees a rescuer or donor in both training and validation folds. Thresholds are fitted out-of-fold, stalls are checked on a future-week holdout, and the donor popularity baseline uses training folds only. Calibration matters because decisions use expected ringgit.

Errors are informative. Healthy pets have a 14% stall rate, so at a 0.5 cut-off the stall model's false-negative rate is 98.8% while false positives are 0.5%: it under-alerts easy cases and is cautious on complex medical ones. Dogs (AUC 0.732) are harder than cats (0.754). Because the feed ranks by calibrated risk with a 0.55 funding floor, these errors change ordering, not funding decisions. Donor top-decile precision (0.2314) barely beats the logistic baseline (0.2286), so the digest ranks by expected gift rather than claiming precise individual probabilities. For fraud, older accounts reusing photos are hardest, which is why review and block are separate human tiers.

## Anti-abuse and security

Each form needs a single-use HMAC-signed nonce bound to its form, with two-hour expiry, 900 ms minimum dwell time and a hidden honeypot. Idempotency keys return the original donation on replay and raise HTTP 409 if another client reuses the key. Per-client and per-actor rate limits, a 64 KiB body cap, strict validation and RM 5 to RM 2,000 bounds limit flooding. Velocity (three gifts in 60 seconds), amount (RM 1,000 or more), amount above six times the donor's profile average, or 20 gifts to one mission in ten minutes place a donation in `pending_review`; funds stay out of escrow until an operator approves. Queries are parameterised, SQLite runs in WAL mode, and `/api/admin/*` accepts an optional `X-Admin-Key` lock.

## Reproducibility and deployment

All data is synthetic, generated by `src/ml/generator.py` from fixed seeds and calibrated to public summary statistics; no competition data is downloaded or redistributed and PetFinder.my is never queried live. `python -m src.ml.train_all --force-data` regenerates data, retrains every model and rewrites `artifacts/metrics.json` in about 128 seconds on CPU. `pytest -q` runs 48 ML, API and adversarial tests; `notebooks/01_modeling_and_validation.ipynb` reproduces every table and figure. The app is FastAPI, SQLite and vanilla JavaScript with no build step: run `./start.ps1`, `./start.sh` or `docker compose up --build`, then open `http://localhost:8000`. The database self-seeds on first start.

## Limitations and roadmap

Results are conditional on a synthetic world calibrated to public statistics, not real PetFinder.my outcomes. The policy simulation assumes transfer to holdout latent demand. Payments, sponsor money and payouts are sandbox hooks awaiting a licensed gateway and escrow partner. Text is English-first and vision is limited to photo counts and reuse similarity. Next steps: pilot with five to ten verified rescuers, refit on opt-in real outcomes with temporal validation, integrate FPX/card and KYC payouts, and add a lightweight image encoder.

## Why PawPulse fits the rubric

Every tab is model-driven: Discover ranks stalled pets, Studio optimises goals and blocks fraud, Community filters bots, FurKeep routes funds by urgency, and Ops exposes the ledger, review queues and live unit economics. PawPulse targets the main track and all three category awards: Budget Deployment through CPU-only inference and RM 0.072 per-user cost; Community Engagement through verified sharing and storytelling challenges with bot filtering; Premium Feature through FurKeep's transparent rescue-pool split. Validation uses grouped and temporal splits, calibration, baselines and error analysis; the system is reproducible and tested end to end.

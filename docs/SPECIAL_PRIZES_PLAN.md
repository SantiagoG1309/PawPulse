# PawPulse prize strategy

The hackathon awards a Main Track plus three USD 5,000 category prizes. PawPulse is designed so the same working system can be entered in all tracks without changing the submission.

## Scoring rubric mapping

| Criterion (weight) | What judges look for | PawPulse evidence |
|---|---|---|
| **Data Science & Modeling (30%)** | Non-trivial ML, no leakage, calibrated probabilities, baselines, error analysis | Four model families trained on synthetic data calibrated to public PetFinder.my statistics. Grouped CV by rescuer/donor for stalls, funding and donors; chronological holdout for stalls; out-of-fold thresholds and precision-recall operating points for fraud. Baselines: heuristics, logistic regression, LightGBM-only, popularity, random, oracle bound. Calibration (ECE, Brier) and subgroup error analysis (species, age, health) in notebook §3–4. |
| **Impact & Viability (30%)** | Real problem, plausible adoption, clear money flow, positive unit economics, safeguards | All-or-nothing escrow with automatic refunds; five funding sources (success fee, tips, FurKeep, sponsors, pass-through processing); RM 6,071 raised per 1,000 active users vs RM 72 infrastructure (88.7% net margin); Monte Carlo P(net > 0) = 100%; human-in-the-loop review for fraud and risky donations. |
| **Functionality & UX (20%)** | Works on fresh inputs, end-to-end, robust against abuse | Five-tab responsive app; every control calls live APIs; 48 tests cover ML artifacts, happy paths and adversarial edge cases (bot tokens, replay, honeypot, rate limits, malformed/oversized bodies, expiry, refunds, idempotency conflicts). |
| **Operating Cost & Margin (10%)** | Monthly hosting + inference per 1,000 users vs expected funds | RM 0.072 per active user (hosting RM 30, storage/media RM 12, notifications RM 10, trust & safety RM 20, inference RM 0.004 measured on CPU). Cost per user falls to RM 0.054 at 50k users. Live editable calculator in Ops. |
| **Writeup & Demo (10%)** | Clear story, who pays, demo under 3 minutes | `WRITEUP.md` = 1,418 words raw / 1,403 content words (limit 1,500; Kaggle editor counts 1,398 without the H1; verified by script). `DEMO_SCRIPT.md` is timed to 168 s and the rendered demo runs 161 s, showing every tab plus the money flows. |

## Main Track

- **One-line pitch:** PawPulse is the fundraising layer PetFinder.my rescuers actually need: it prices the ask with a funding model, matches each mission to the donors most likely to complete it, routes premium and sponsor money to the most urgent pets, and blocks fraud before it reaches donors.
- **Proof point:** On 764 held-out contexts, AI-selected goals raise expected released funds by RM 26.86 per campaign (+22.2%) and full-funding rate by +10.1 pp over rescuer-requested goals.
- **Why it wins:** It is a complete product with a validated ML core, honest error analysis and a profitable unit model that does not depend on real payment credentials to be tested.

## Budget Deployment Award

- **Claim:** 100% classical, CPU-only inference. No GPU, no large language model, no external AI API. Artifacts total ~1.8 MB; measured latency is milliseconds per request.
- **Cost proof:** Inference costs RM 0.004 per 1,000 active users per month under 3× headroom. Total infrastructure RM 72/month at 1,000 users (1.19% of funds raised). Runs on one small container or even a laptop; `docker compose up --build` starts the whole stack.
- **What to say:** PawPulse shows that thoughtful feature engineering, calibration and decision theory deliver RM 6,071 of rescue funding per 1,000 users while keeping infrastructure under 2% of funds raised.

## Community Engagement Award

- **Claim:** Verified community challenges turn donors and rescuers into advocates, with layered anti-bot controls so points reflect real people.
- **Mechanics:** Share a mission (`CH-SHARE`, 50 pts, requires a real mission reference, one per actor/action/day), publish an original rescue story (`CH-STORY`, 80 pts, ≥140 characters, spam and duplicate content filters), or bring a first-time matched donation (`CH-MATCH`, 120 pts). Leaderboard shows verified actions only; rejected actions are stored with flags.
- **Abuse controls:** HMAC nonces, 900 ms dwell time, honeypot, per-client and per-actor rate limits, link/phone/repetition/diversity spam checks, cross-actor duplicate fingerprinting, daily duplicate-action flagging.
- **What to say:** Every verified share is a distribution channel that costs nothing, and the bot filter keeps the leaderboard trustworthy.

## Premium Feature Award

- **Claim:** **FurKeep**, a RM 5/month membership for pet owners, is a clean two-sided premium feature: the subscriber gets pet-care perks and the satisfaction that RM 3 goes directly to the most urgent open rescue, routed by the stall/urgency model.
- **Transparent split:** RM 3 (60%) rescue pool, RM 2 (40%) platform operations. Each subscription produces a visible simulated payment receipt and allocation card naming the mission funded.
- **Revenue contribution:** At 5% attach rate and 1,000 active users, FurKeep adds RM 150 to rescue funds and RM 100 to platform revenue every month while reinforcing the mission. The ledger and Ops panel show `rescue_pool` credits and the escrow grant separately.
- **What to say:** FurKeep turns pet owners into recurring micro-philanthropists and gives PawPulse a subscription revenue line independent of donation volume.

## Submission assets checklist

- Media Gallery (submitted): video https://youtu.be/aT58qapFfuQ (161 s, unlisted), seven captioned screenshots (`01-discover`, `02-studio-analysis`, `03-studio-redflag`, `04-community`, `05-furkeep`, `01c-mission-modal`, `06b-ops-economics`), and card image `media/kaggle_card_560x280.png` (`media/cover.png` remains the 1200×630 cover source).
- Public GitHub repository (MIT): https://github.com/SantiagoG1309/PawPulse
- Live app: https://pawpulse-buoz.onrender.com
- Public Kaggle dataset: https://www.kaggle.com/datasets/keving1309/pawpulse-repo-pack
- Kaggle notebook: https://www.kaggle.com/code/keving1309/pawpulse-ai-fur-good-modeling-validation (executed v5, 0 errors; still Private pending phone verification and attached to the submitted writeup, which displays Kaggle's notice that it becomes public automatically after the competition ends). Source: `notebooks/01_modeling_and_validation.ipynb`.
- Submitted writeup: https://www.kaggle.com/competitions/petfinder-ai-fur-good/writeups/new-writeup-1797625797356 (`WRITEUP.md`, 1,418 raw / 1,403 content words); confirmation screenshot `docs/submission_writeup_submitted.png`.

## Positioning against typical hackathon entries

Many entries stop at a pet-matching classifier or a donation dashboard. PawPulse differentiates by turning predictions into decisions with ringgit value (goal optimizer, expected gift, expected released funds), by showing an end-to-end ledger where every flow is auditable, and by reporting where the model is weak (donor top-decile precision, fraud recall at the block threshold, oracle headroom) instead of hiding it.

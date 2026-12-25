# PawPulse — Kaggle submission receipt

**Competition:** PetFinder.my — AI Fur Good (hackathon)
**Deadline:** 28 February 2027, 6:59 PM GMT-5
**Submitted:** 19 December 2026
**Writeup status:** **Submitted!** — checklist **7/7 complete**
**Submitted writeup URL:** https://www.kaggle.com/competitions/petfinder-ai-fur-good/writeups/new-writeup-1797625797356
**Confirmation screenshot:** [`submission_writeup_submitted.png`](submission_writeup_submitted.png)

## Submitted writeup

| Field | Value |
|---|---|
| Title | PawPulse: AI-Guided Micro-Fundraising for PetFinder.my Rescuers |
| Subtitle | Calibrated stall, funding, donor and fraud models turn small pledges into fully funded rescue missions at RM 0.072 per user. |
| Card / thumbnail | `media/kaggle_card_560x280.png` (560×280) uploaded and cropped |
| Submission Track | Main Track |
| Project Description | `WRITEUP.md` body without leading H1; Kaggle editor count **1398 Words** (limit 1,500) |
| Word count (repo script) | **1,418 raw words / 1,403 content words**; `scripts/verify_writeup.py` → `RESULT: OK` |
| Media Gallery | YouTube video `aT58qapFfuQ` + 7 captioned screenshots (see below) |
| Project Links | 4 external links + private Kaggle notebook + public Kaggle dataset (see below) |

### Media Gallery (saved in submitted writeup)

- Video: **https://www.youtube.com/watch?v=aT58qapFfuQ** — "PawPulse — AI-guided micro-fundraising for PetFinder.my rescuers (demo)", author Kevin Garcia, YouTube ID `aT58qapFfuQ`, uploaded **Unlisted**, duration **161.44 s** (≤180 s), expressive neural voice-over (`en-US-AvaMultilingualNeural` via edge-tts).
- Screenshots:
  1. `media/01-discover.png` — "Discover — AI-ranked Rescue Missions and donor digest"
  2. `media/02-studio-analysis.png` — "Rescuer Studio — AI goal optimizer and fraud pre-check"
  3. `media/03-studio-redflag.png` — "Fraud Shield — red-flag application blocked with nine rules"
  4. `media/04-community.png` — "Community — verified challenges with bot filtering"
  5. `media/05-furkeep.png` — "FurKeep — RM 5/month membership routing RM 3 to rescues"
  6. `media/01c-mission-modal.png` — "Mission detail — forecast, escrow and simulated payout"
  7. `media/06b-ops-economics.png` — "Ops & Impact — ledger and live unit economics"

### Project Links (saved in submitted writeup)

| Link title | URL / resource | Notes |
|---|---|---|
| PawPulse Live App | https://pawpulse-buoz.onrender.com | Deployed live app |
| GitHub Repository - PawPulse | https://github.com/SantiagoG1309/PawPulse | Public, MIT |
| Demo Video (161 s) | https://youtu.be/aT58qapFfuQ | Unlisted YouTube |
| Modeling & Validation Notebook | https://github.com/SantiagoG1309/PawPulse/blob/main/notebooks/01_modeling_and_validation.ipynb | Notebook source mirror |
| PawPulse AI Fur Good Modeling Validation | https://www.kaggle.com/code/keving1309/pawpulse-ai-fur-good-modeling-validation | Kaggle Notebook, executed v5 COMPLETE, 22 cells / 7 figures / 0 errors. Still Private because Kaggle requires phone verification to publish now; attached to the submitted writeup, which shows Kaggle's notice: *"Private Notebook. This notebook will become public once the competition ends."* |
| PawPulse Synthetic Repo Pack: Data, Models, Code | https://www.kaggle.com/datasets/keving1309/pawpulse-repo-pack | Public Kaggle Dataset, ~4.2 MB (zip), 35 files: synthetic CSVs, trained artifacts and `src/ml/` code |

## Live deployment verification

- URL: **https://pawpulse-buoz.onrender.com**
- Host: Render free Web Service `PawPulse` (Docker), service ID `srv-dcip1lmtlv9c738ijq6g`, deploy `dep-dcip1lutlv9c738ijqr0`, commit `9e0201e2b371e0ccf6a0bd14caf2f299ea0338ed`.
- Latest verification (24 Dec 2026):
  - `GET /` → HTTP 200, 27,174 bytes, contains `PawPulse`; full local E2E run of all 13 demo flows passed with 0 page errors and 0 console errors.
  - `GET /health` → HTTP 200 `{"status":"ok","service":"pawpulse"}` (first request after sleep may briefly return 502 while Render cold-starts; retry succeeds).
  - `GET /api/health` → HTTP 200 `{"status":"ok","product":"PawPulse","version":"1.0.0","database":"ready","missions_in_world":140,"payments":"simulated_test_mode"}`.
  - `GET /api/admin/economics?active_users=1000` → HTTP 200; RM 6,071.29 raised, RM 72.01 infra/inference (RM 0.072/user, 1.19% of funds raised), RM 638.53 revenue, RM 566.52 net, 88.7% margin; AI uplift +RM 951.12 (+20.93%) vs RM 4,545.17 baseline.
  - Live Playwright smoke test on Render: Discover, Studio analysis, Community, FurKeep and Ops economics all loaded with 0 page errors, 0 console errors and 0 failed network responses.
- Cold start: Render free tier may sleep after idle; first request can take ~50 s. `.github/workflows/keepalive.yml` pings `/health` every 10 minutes and retries Render cold starts for up to ~3 minutes.
- Payments are simulated (`simulated_test_mode`): `sim_dona_*`, `sim_furk_*`, payouts `simulated_paid`.

## Model and economics summary (from `artifacts/metrics.json`, 16 Dec 2026)

- **Stall/urgency:** AUC 0.7466, PR-AUC 0.5106, Brier 0.1595, ECE 0.0084 (temporal holdout AUC 0.7606, PR 0.5323).
- **Funding:** AUC 0.7790, PR-AUC 0.7624, Brier 0.1912. Goal optimizer RM 147.71 mean released funds vs RM 120.85 requested (+22.2%, bootstrap 95% CI 12.77–40.98); full-funding rate 58.25% vs 48.17%.
- **Donor:** AUC 0.6937, PR-AUC 0.1885, Brier 0.0791; top-3 digest hit rate 0.5069, nDCG@3 0.2611; gift-amount MAE RM 10.42 vs RM 21.72 naive.
- **Fraud Shield:** AUC 0.8549, PR-AUC 0.4350, Brier 0.0505; thresholds review 0.2731 / block 0.5462; hybrid 0.9 ensemble + 0.1 Isolation Forest + 11 rules.
- **Unit economics (1,000 users):** notebook 1,500-run Monte Carlo P(net > 0) = 100%, P(AI uplift > 0) = 100%, P(margin > 80%) = 99.6%. Live endpoint default 2,000 sims reports the same first two and 99.45% for margin > 80%.

## Repository and evidence

- GitHub: https://github.com/SantiagoG1309/PawPulse — public, MIT `LICENSE`, `main`.
- Commit `9e0201e` deployed to Render; later commits add the 560×280 Kaggle card, keepalive workflow, submission receipt and updated links/statuses in `README.md`, `DEMO_SCRIPT.md`, `docs/SUBMISSION_CHECKLIST.md`, `docs/SPECIAL_PRIZES_PLAN.md`, `kaggle_submission/README.md` and `scripts/build_submission_package.py`.
- Local verification (24 Dec 2026): 48 pytest tests passed; notebook 22 cells / 11 code cells / 7 figures / 0 errors; writeup verifier `RESULT: OK`; demo video 161.44 s (10,050,276 bytes, 1280×720 H.264/AAC, neural voice-over, full ffmpeg decode OK); local fresh-DB Playwright E2E passed all 13 demo flows with 0 page/console errors; `kaggle_submission` rebuilt byte-identical to root files.
- Rules accepted on competition page: *"You have accepted the rules for this competition."*
- Post-submission changes are allowed by retracting/editing/resubmitting until the 28 Feb 2027 deadline; the entry remains submitted unless manually retracted.

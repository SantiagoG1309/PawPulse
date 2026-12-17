# Kaggle submission package — PawPulse

Competition: **PetFinder.my — AI Fur Good** · Deadline: **28 February 2027**

This folder holds copy-ready artefacts for the Kaggle **Submit** form. Everything here is generated from the repository root by `python scripts/build_submission_package.py`.

## Links

| Item | Link / status |
|---|---|
| Public GitHub repository (MIT) | https://github.com/SantiagoG1309/PawPulse |
| Public Kaggle notebook | _upload `notebooks/01_modeling_and_validation.ipynb` → paste URL here_ |
| Live project link | _deploy `Dockerfile` (Hugging Face Spaces / Render / VPS) → paste URL here_ |
| Demo video (152 s, ≤ 180 s limit) | Ready: [`media/demo-pawpulse.mp4`](media/demo-pawpulse.mp4) (1280×720 H.264/AAC, synthetic Windows Zira voice-over). _Upload to YouTube → paste URL here_ |

## Submission fields

- **Title:** PawPulse: AI-Guided Micro-Fundraising for PetFinder.my Rescuers
- **Subtitle:** Calibrated stall, funding, donor and fraud models that turn small pledges into fully funded rescue missions, at RM 0.072 infrastructure cost per active user.
- **Writeup:** paste [`writeup.md`](writeup.md) — 1,418 words (hard limit 1,500; verify with `python scripts/verify_writeup.py`).
- **Notebook:** [`notebooks/01_modeling_and_validation.ipynb`](notebooks/01_modeling_and_validation.ipynb) — 22 cells, 7 figures, executed with 0 errors; needs no competition data (all inputs are synthetic CSVs produced by the repo).
- **Cover / thumbnail:** [`media/cover.png`](media/cover.png) (1200×630).
- **Media Gallery screenshots:** `media/01-discover.png`, `02-studio-analysis.png`, `03-studio-redflag.png`, `04-community.png`, `05-furkeep.png`, `06-ops-top.png`, `06b-ops-economics.png`, `01c-mission-modal.png`.
- **Demo video script:** [`demo_script.md`](demo_script.md) (168 s timed shot list; record with OBS / Xbox Game Bar, upload unlisted YouTube, ≤ 180 s).
- **Tags:** `animal-welfare`, `tabular`, `lightgbm`, `calibration`, `fraud-detection`, `unit-economics`, `fastapi`.

## Compliance checklist (competition rules)

- [x] Working system testable on fresh inputs (`.\start.ps1 -ResetDb`, 48 pytest tests passing).
- [x] Notebook runs end to end on public synthetic inputs; no competition data redistributed.
- [x] No scraping or live querying of PetFinder.my.
- [x] Purely digital fundraising (no physical merchandise, warehousing or delivery logistics).
- [x] All payments, sponsor money and payouts labelled simulated (`sim_dona_*`, `sim_furk_*`, `simulated_paid`).
- [x] OSI-approved licence (MIT).
- [x] Demo video rendered locally (`media/demo-pawpulse.mp4`, 152 s, screen capture of the real app on a fresh DB with synthesised voice-over).
- [ ] Video uploaded to YouTube and linked (requires user's account).
- [ ] Live public URL deployed (Dockerfile ready; requires a hosting account).
- [ ] Kaggle notebook published and writeup submitted (requires user's Kaggle login).

Full step-by-step instructions: [`../docs/SUBMISSION_CHECKLIST.md`](../docs/SUBMISSION_CHECKLIST.md).

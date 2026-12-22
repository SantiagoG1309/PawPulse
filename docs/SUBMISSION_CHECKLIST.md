# Kaggle submission checklist — PawPulse

Competition: [PetFinder.my — AI Fur Good](https://www.kaggle.com/competitions/petfinder-ai-fur-good)
Deadline: **28 February 2027, 6:59 PM GMT-5**
**Status: SUBMITTED on 19 December 2026 — 7/7 checklist complete.**

Submitted writeup: https://www.kaggle.com/competitions/petfinder-ai-fur-good/writeups/new-writeup-1797625797356
Confirmation screenshot: [`submission_writeup_submitted.png`](submission_writeup_submitted.png) · Receipt: [`SUBMISSION_RECEIPT.md`](SUBMISSION_RECEIPT.md)

## 1. Required deliverables

| Deliverable | Status | Where / how |
|---|---|---|
| Working entry testable on fresh inputs | **Done** | Local app at `http://localhost:8000`; live at https://pawpulse-buoz.onrender.com; fresh DB auto-seeds on start; 48 automated tests |
| Writeup, ≤1,500 words (target 1,350–1,490) | **Done & submitted** | `WRITEUP.md` = 1,418 words (raw tokens) / 1,403 content words; Kaggle editor displayed 1,398 words for the body without the H1; `python scripts/verify_writeup.py` prints `RESULT: OK` |
| Demo video ≤3 minutes | **Done & linked** | `media/demo-pawpulse.mp4` — 161.44 s, 1280×720 H.264/AAC, 10,050,276 bytes, 13 narration segments (expressive neural Microsoft Ava TTS via `edge-tts`, no longer the robotic Windows Zira voice). Uploaded **Unlisted** on YouTube: https://youtu.be/aT58qapFfuQ (ID `aT58qapFfuQ`) and embedded in the submitted writeup Media Gallery |
| Reproducible public notebook | **Executed v5, attached to submitted writeup** | `keving1309/pawpulse-ai-fur-good-modeling-validation` — 22 cells, 7 figures, 0 errors, v5 COMPLETE (https://www.kaggle.com/code/keving1309/pawpulse-ai-fur-good-modeling-validation). Still **Private** because Kaggle requires phone verification to make a notebook public immediately; the submitted writeup shows Kaggle's notice: *"Private Notebook. This notebook will become public once the competition ends."* Competition overview also notes private notebooks attached to a writeup become public automatically after the deadline. Public dataset pack: https://www.kaggle.com/datasets/keving1309/pawpulse-repo-pack |
| Public GitHub repository (OSI license) | **Done** | MIT `LICENSE`; https://github.com/SantiagoG1309/PawPulse (`main`, public) |
| Public live project link | **Done** | https://pawpulse-buoz.onrender.com — Render free Web Service (Docker), commit `9e0201e`; `/health` and `/api/health` verified HTTP 200. Keepalive workflow `.github/workflows/keepalive.yml` pings `/health` every 10 minutes (first request after long idle may cold-start ~50 s) |
| Media Gallery: cover/card, screenshots, video | **Done** | Card `media/kaggle_card_560x280.png` (560×280) uploaded; video `https://www.youtube.com/watch?v=aT58qapFfuQ` recognized; 7 captioned screenshots uploaded: `01-discover.png`, `02-studio-analysis.png`, `03-studio-redflag.png`, `04-community.png`, `05-furkeep.png`, `01c-mission-modal.png`, `06b-ops-economics.png` |
| Project links | **Done** | External links: live app, GitHub repo, YouTube demo, GitHub notebook; Kaggle resources: private notebook `PawPulse AI Fur Good Modeling Validation` and public dataset `PawPulse Synthetic Repo Pack: Data, Models, Code` |
| No competition data redistributed | **Compliant** | All `data/` files are synthetic (`src/ml/generator.py`); repo never downloads PetFinder.my data |
| Purely digital fundraising | **Compliant** | No physical merchandise, warehousing or delivery; all payments simulated test mode |
| No live scraping/querying PetFinder.my | **Compliant** | No network calls to PetFinder.my anywhere in code or notebook |
| AI/ML is core | **Compliant** | Four model families drive feed ranking, goal pricing, donor digest, fraud checks and FurKeep routing |

## 2. Writeup fields (as submitted)

**Title:** PawPulse: AI-Guided Micro-Fundraising for PetFinder.my Rescuers

**Subtitle:** Calibrated stall, funding, donor and fraud models turn small pledges into fully funded rescue missions at RM 0.072 per user.

**Card and Thumbnail Image:** `media/kaggle_card_560x280.png` (560×280 crop of the PawPulse card); `media/cover.png` remains the 1200×630 cover source.

**Submission Track:** Main Track (single track selected automatically).

**Overview / body:** `WRITEUP.md` without the leading H1; Kaggle editor displayed **1398 Words** (limit 1,500). Do not append extra sections in the Kaggle editor without re-running `scripts/verify_writeup.py`.

**Attachments (saved in submitted writeup):**
- Media Gallery: YouTube video `https://www.youtube.com/watch?v=aT58qapFfuQ` + 7 captioned screenshots (`01-discover`, `02-studio-analysis`, `03-studio-redflag`, `04-community`, `05-furkeep`, `01c-mission-modal`, `06b-ops-economics`).
- Project links:
  - PawPulse Live App — https://pawpulse-buoz.onrender.com
  - GitHub Repository - PawPulse — https://github.com/SantiagoG1309/PawPulse
  - Demo Video (161 s) — https://youtu.be/aT58qapFfuQ
  - Modeling & Validation Notebook — https://github.com/SantiagoG1309/PawPulse/blob/main/notebooks/01_modeling_and_validation.ipynb
  - Kaggle Notebook — `PawPulse AI Fur Good Modeling Validation` (Private; becomes public after competition ends)
  - Kaggle Dataset — `PawPulse Synthetic Repo Pack: Data, Models, Code` (Public)
- Tags (suggested): `animal-welfare`, `tabular`, `lightgbm`, `calibration`, `fraud-detection`, `causal-inference`, `unit-economics`, `fastapi`.

## 3. Final local verification (executed before submitting)

```powershell
cd C:\Users\kevxn\Desktop\PawPulse
.\.venv\Scripts\python.exe scripts\verify_writeup.py          # RESULT: OK — 1,418 raw / 1,403 content words
.\.venv\Scripts\python.exe -m pytest -q                        # 48 passed
.\.venv\Scripts\python.exe scripts\execute_notebook.py notebooks\01_modeling_and_validation.ipynb   # 22 cells, 7 figures, 0 errors
.\.venv\Scripts\python.exe notebooks\01_modeling_and_validation.py   # .py twin exits 0
.\start.ps1 -ResetDb                                           # fresh world, open http://localhost:8000
```

Manual smoke test on the fresh world (historical checklist, ≈3 minutes):
1. Discover loads hero, 10 feed cards, donor digest with 3 ranked missions.
2. Donate RM 50 with tip to an open mission → receipt with `sim_dona_…`; mission raised increases.
3. Donate RM 1,500 → response shows held for review; Ops → Flagged donations → Approve → status cleared and ledger grows.
4. Studio → *Real rescue (verified)* → Analyze → Publish → stage `live`; search the new pet in Discover.
5. Studio → *New rescuer (unverified)* → Analyze → AI suggests a lower goal than RM 900.
6. Studio → *Red-flag test* → Analyze → **BLOCK & ESCALATE**, nine rules; publish → blocked (hidden from Discover).
7. Community → submit a ≥140-character story → +80 points; leaderboard updates.
8. FurKeep → Subscribe (RM 5 simulated) → allocation card shows RM 3 to an open mission; FurKeep stats increase.
9. Ops → ledger, payouts, model performance, live economics (RM 6,071 raised, RM 72 cost, 88.7% margin); Recalculate works.
10. `GET /api/health` returns `{"status":"ok", ..., "payments":"simulated_test_mode"}`.

## 4. GitHub (done)

- Public repository: https://github.com/SantiagoG1309/PawPulse (MIT, `main`).
- `.gitignore` excludes `.venv/`, `data/pawpulse.db*`, caches and local secrets. Committed artifacts: trained model `.joblib` files, synthetic CSVs, metrics/OOF files, executed notebook, media, docs.
- Remote `main` deployed on Render at commit `9e0201e2b371e0ccf6a0bd14caf2f299ea0338ed`; later commits only update submission links/docs, the 560×280 card and the keepalive workflow.
- Identity used: `Kevin Garcia <kevxn_garcxa@outlook.com>`; `gh` authenticated as `SantiagoG1309`.

## 5. Live project link (done)

**Deployed:** https://pawpulse-buoz.onrender.com on Render free Web Service `PawPulse` (service ID `srv-dcip1lmtlv9c738ijq6g`, deploy `dep-dcip1lutlv9c738ijqr0`, Docker runtime, `PORT` from Render, `PAWPULSE_DB_PATH=/app/runtime/pawpulse.db` on the container's ephemeral filesystem; the SQLite world auto-seeds on start/redeploy). `/health`, `/api/health` and `/` verified HTTP 200; live UI loaded with 0 console errors in Opera GX.

The app must run a Python process (FastAPI + SQLite + joblib models), so static-only GitHub Pages cannot host it. Primary deployment is done; the table below keeps fallback options for reference:

| Option | Steps | Notes |
|---|---|---|
| **Render (in use)** | Web Service from GitHub repo → Docker → PORT env → free instance | Free tier sleeps after idle; keepalive workflow reduces cold starts; first request may take ~50 s |
| **Hugging Face Spaces (fallback)** | Create a public Space with SDK = Docker; push this repo to the Space remote | `Dockerfile` runs as-is; set `PAWPULSE_DB_PATH=/tmp/pawpulse.db` if needed; 2 vCPU / 16 GB free tier is ample |
| **Any VPS** | `docker compose up -d --build` | Put Caddy/Nginx with TLS in front; restrict or protect `/api/admin/*` with `PAWPULSE_ADMIN_KEY` |
| **Local tunnel (temporary)** | `.\start.ps1` then `cloudflared tunnel --url http://localhost:8000` | Temporary link only; run only during judging |

After deployment, set `PAWPULSE_ADMIN_KEY` to a private value and share the header only with judges if admin access is needed; public tabs (Discover, Studio, Community, FurKeep) do not require it.

## 6. Demo video (done — `media/demo-pawpulse.mp4`)

**Uploaded unlisted:** https://youtu.be/aT58qapFfuQ — title *"PawPulse — AI-guided micro-fundraising for PetFinder.my rescuers (demo)"*, channel Kevin Garcia, video ID `aT58qapFfuQ`. Source: 161.44 s, 1280×720, H.264 + AAC, 10,050,276 bytes, 13 narration segments, zero browser console errors during capture; expressive neural voice-over (`en-US-AvaMultilingualNeural` via `edge-tts`, replacing the earlier robotic Windows Zira narration). Embedded in the submitted Kaggle writeup Media Gallery.

Regenerate it at any time:

```powershell
# 1. fresh world (stop the running server first, delete data\pawpulse.db*, then start the server)
.\start.ps1 -ResetDb
# 2. in a second terminal
.\.venv\Scripts\python.exe -m pip install playwright edge-tts   # dev-only recording + neural TTS dependencies
.\.venv\Scripts\python.exe scripts\synth_demo_voice.py
.\.venv\Scripts\python.exe scripts\record_demo.py
```

Optional improvement for the final judging round: re-record with a human voice following `DEMO_SCRIPT.md` in OBS / Xbox Game Bar `Win+G`, keep it under 180 s, upload unlisted and replace the Media Gallery video URL before the 28 Feb 2027 deadline.

## 7. Kaggle notebook and dataset

- **Public dataset:** https://www.kaggle.com/datasets/keving1309/pawpulse-repo-pack — status ready, ~10 MB, 36 files (synthetic CSVs, trained artifacts, `src/`, `scripts/`, metadata); returns HTTP 200 anonymously.
- **Notebook:** https://www.kaggle.com/code/keving1309/pawpulse-ai-fur-good-modeling-validation — executed in browser UI as **v5 COMPLETE** (log errors none; stdout shows all cells finished including economics, fraud demo and live inference). Kaggle editor cell 20 resolves `ROOT` from `/kaggle/input/**/artifacts/metrics.json`; robust registry wrapper refits `fraud_iforest` if a sklearn pickle is incompatible; compat shim sets `LogisticRegression.multi_class="auto"` if missing. Figures render from the attached `pawpulse-repo-pack` dataset, with no competition data.
- **Visibility:** still **Private** because the account has no verified phone and Kaggle Share → Public opens the phone-verification modal ("Enter your phone number and we'll send you a code"). The notebook is attached under the submitted writeup's Project Links; the writeup shows: *"Private Notebook. This notebook will become public once the competition ends."* The competition overview confirms private notebooks attached to a writeup become public automatically after the deadline. If phone verification is completed before the deadline, use Share → Public to make it public immediately.
- **Reproduction source in repo:** `notebooks/01_modeling_and_validation.ipynb` (22 cells, 11 code, 7 figures, 0 errors) and its `.py` twin. If rebuilding from scratch: upload the repo pack as a Kaggle Dataset, import the notebook, set Internet off, Accelerator None, persistence Files only, Run All.

## 8. Submission (done)

- **Submitted:** 19 December 2026; writeup status banner **"Submitted!"**; checklist **7/7 complete**.
- **Submitted writeup URL:** https://www.kaggle.com/competitions/petfinder-ai-fur-good/writeups/new-writeup-1797625797356
- Confirmation screenshot: `docs/submission_writeup_submitted.png`.
- Rules accepted on the competition page ("You have accepted the rules for this competition.").
- Can still retract, edit and resubmit before **28 February 2027, 6:59 PM GMT-5**; later changes to the writeup must keep the word count ≤1,500.

## 9. Known gaps / optional polish

- [x] GitHub repository pushed publicly: https://github.com/SantiagoG1309/PawPulse (MIT, public, `main`).
- [x] Demo video rendered locally: `media/demo-pawpulse.mp4` (161 s, 720p, neural voice-over).
- [x] Writeup verified: `WRITEUP.md` 1,418 words (raw) / 1,403 content words; 48 tests passing; notebook executed 0 errors.
- [x] Demo video uploaded to YouTube (unlisted) and linked in the Media Gallery: https://youtu.be/aT58qapFfuQ.
- [x] Live public URL deployed: https://pawpulse-buoz.onrender.com.
- [x] Kaggle dataset uploaded publicly; Kaggle notebook executed v5 and attached to the submitted writeup. Immediate public notebook visibility remains gated by Kaggle phone verification; it becomes public after the competition ends via the writeup attachment.
- [x] Kaggle writeup submitted with title, subtitle, card, track, Media Gallery (video + 7 screenshots), Project Description and Project Links.

### Optional: re-record in your own voice

The uploaded video now uses a natural neural voice (Microsoft Ava via `edge-tts`) instead of the robotic Windows Zira voice. To replace it with your own voice: `.\start.ps1 -ResetDb`, open `http://localhost:8000` at 1280×800+, follow `DEMO_SCRIPT.md` second by second in OBS / Xbox Game Bar (`Win+G`), keep it under 180 s, upload the result to YouTube (unlisted), and edit the writeup Media Gallery video URL before the deadline.

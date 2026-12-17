# PawPulse architecture

## 1. Design goals

1. **ML is the product, not decoration.** Every user-facing list, recommendation, price (goal) and risk decision is produced by a trained model or a deterministic rule layered on top of one.
2. **A judge can run everything in under a minute.** CPU-only inference, SQLite, no build step, no external services, synthetic world auto-seeded at first start.
3. **Money is treated like money.** All-or-nothing escrow, double-entry-style ledger buckets, idempotent donations, risk holds, simulated payouts and automatic refunds on expiry.
4. **Abuse is expected.** Single-use HMAC nonces, dwell time, honeypots, rate limits, payload caps, input validation, optional admin key.
5. **Reproducible claims.** Validation is group/temporal, thresholds are out-of-fold, metrics and OOF predictions are saved to `artifacts/`.

## 2. Runtime topology

```
┌──────────────────────────── Browser (app/static) ────────────────────────────┐
│ index.html + styles.css (system fonts, responsive, 5 tabs)                   │
│ app-core.js        shared state, API client, nonce cache, securedPost, tabs  │
│ app-discover.js    overview, feed, mission modal, AI digest, donate modal    │
│ app-studio.js      presets, POST /api/studio/analyze, curve, publish         │
│ app-community-furkeep.js  challenges, leaderboard, FurKeep checkout          │
│ app-ops.js         tiles, queues, ledger, payouts, economics, MC chart       │
└──────────────────────────────────┬───────────────────────────────────────────┘
                                   │ HTTP JSON + form nonce tokens
┌──────────────────────────────────▼───────────────────────────────────────────┐
│ FastAPI (src/backend/main.py)                                                │
│  request body cap 64 KiB → JSON object check → route → services → SQLite     │
│  exception handlers: ApiError, BotCheckError(403), RateLimitError(429),     │
│  RequestValidationError(422), generic(500); static files + SPA index          │
├──────────────────────────────────────────────────────────────────────────────┤
│ services.py   business logic, state machines, serializers                    │
│ db.py         schema creation, meta, deterministic world seeding             │
│ ledger.py     bucket accounting: escrow, platform, rescue_pool, sponsor_pool,│
│               rescuer_payouts, refunds                                       │
│ security.py   nonce issue/verify, rate limiter, honeypot, spam checks,       │
│               simulated payments (sim_dona_/sim_furk_, test mode)            │
├──────────────────────────────────────────────────────────────────────────────┤
│ src/ml/registry.py  ModelRegistry singleton (thread-safe, timed, telemetry)   │
│  stall_lgbm + text_svd → funding_clf → donor_clf + donor_amount_reg →        │
│  fraud_clf + fraud_iforest + fraud_thresholds                                │
│ src/ml/economics.py unit_economics, monte_carlo_economics, donor_targeting_ab,│
│                     cost_scenarios                                           │
└──────────────────────────────────────────────────────────────────────────────┘
```

## 3. Data model (SQLite, WAL mode)

| Table | Key columns | Notes |
|---|---|---|
| `meta` | key/value | Seeding marker (`seeded`), schema version |
| `missions` | `id`, `pet_name`, `species` (1 dog / 2 cat), `breed`, `state`, `rescuer_name`, `rescuer_verified`, `rescuer_trust`, `goal_myr`, `raised_myr`, `duration_days`, `deadline_at`, `status`, `source` (`seed`/`studio`), `urgency_score`, `p_funded`, `expected_released_myr`, `stall_risk_pct`, `risk_tier`, `risk_score`, `description`, `photo_amt`, `video_amt`, `vaccinated`, `health`, `age_months`, `species_label`, `features` | Statuses: `open`, `funded`, `expired`, `pending_review`, `blocked`, `rejected` |
| `applications` | `id`, `mission_id`, `applicant_name`, `org_type`, `state`, `risk_score`, `risk_probability`, `supervised_probability`, `anomaly_percentile`, `tier` (`allow`/`review`/`block`), `decision`, `reasons` JSON, `rule_hits` JSON, `features` JSON, `status` (`pending`/`approved`/`rejected`), `reviewer_note`, `source` | Every Studio publish inserts one application row; seeded world adds 20 pending applications |
| `donations` | `id`, `ref`, `mission_id`, `donor_id`, `donor_name`, `amount_myr`, `tip_myr`, `method`, `channel`, `status`, `risk_flags` JSON, `client_id`, `idempotency_key`, `created_at` | Statuses: `cleared`, `pending_review`, `rejected`, `refunded` |
| `ledger` | `id`, `ts`, `ref`, `bucket`, `direction` (`in`/`out`), `amount_myr`, `mission_id`, `memo` | Append-only; balances derived by `SUM(in) − SUM(out)` per bucket |
| `challenges` | `id`, `title`, `description`, `points`, `requires_ref` | `CH-SHARE` 50, `CH-STORY` 80, `CH-MATCH` 120 |
| `challenge_actions` | `id`, `challenge_id`, `actor_name`, `content`, `action_ref`, `verified`, `flags` JSON, `points_awarded`, `client_id`, `created_at` | Verified actions feed leaderboard; rejected actions stored with flags |
| `subscriptions` | `id`, `subscriber_name`, `email`, `pet_name`, `price_myr`, `rescue_share_myr`, `platform_share_myr`, `method`, `payment_ref`, `allocated_mission_id`, `grant_myr`, `created_at` | FurKeep; RM 3 rescue share routed to highest-urgency open mission |
| `sponsors` | seeded sponsor pool | RM 500 per 1,000 MAU, 85% pass-through representation |

All access uses parameterised queries. Writes that touch donations + missions + ledger run inside a single SQLite transaction.

## 4. State machines

### 4.1 Donation

```
POST /api/donations
  rate limit (6 / 60 s per client) → validate mission_id, amount RM 5–2,000, method
  → validate donor name → honeypot → idempotency lookup
       ├─ same key + same client  → return stored result (idempotent_replay = true)
       └─ same key + other client → 409 idempotency_conflict
  → verify nonce (form = donate)
  → mission exists / status == open / deadline not passed (else 404 / 409 mission_closed / 409 mission_expired)
  → risk flags: high_amount (≥ RM 1,000), amount_vs_profile (> 6× donor avg),
                donation_velocity (≥ 3 cleared/pending from this client in 60 s),
                mission_burst (≥ 20 cleared to mission in 10 min)
  → if any flag: status = pending_review, payment status = authorized_pending_review,
                 NO escrow credit, held_for_review = true
  → else: status = cleared, escrow += amount, payment succeeded (sim_dona_… ref)
          if raised >= goal: mission = funded, escrow −= released,
                             platform += 5% fee, rescuer_payouts += 95%, simulated payout row
```

`POST /api/admin/donations/{id}/decision` (`approve` / `reject`): only for `pending_review`; approve requires the mission to still be `open` (else 409 `mission_closed`), then credits escrow and possibly funds; reject voids the hold. Second decision → 409 `already_reviewed`.

Deadline settlement (`POST /api/admin/settle-expired`): open missions with `deadline_at < now` become `expired`; raised escrow is moved back out to `refunds`; cleared donations become `refunded`. Pending-review donations stay pending for manual rejection.

### 4.2 Studio mission / application

```
POST /api/missions
  rate limit (10 / 60 s) → honeypot → nonce (form = studio) → validate fields
  → score_campaign (funding + goal optimizer + stall risk)
  → score_fraud (hybrid + rules)
  → insert mission + application + decision:
       allow → mission status open,      application approved, stage live
       review → mission status pending_review, application pending, stage pending_review
       block  → mission status blocked,  application pending, stage blocked
```

Ops `POST /api/admin/applications/{id}/decision`: only `pending` rows; approve flips `pending_review` or `blocked` missions to `open` and resets the deadline to now + duration; reject flips those mission states to `rejected`. Decided rows → 409. Only `open` and `funded` missions can receive donations.

### 4.3 Community challenge

`POST /api/challenges/{id}/complete`: rate limit (12/60 s client, 8/60 s per actor) → honeypot → nonce (`challenge`) → validation → challenge-specific checks:

- `CH-SHARE`: `action_ref` must be an existing mission id; one verified share per actor + mission + day (duplicates flagged `duplicate_action_today`, 0 points).
- `CH-STORY`: `content` ≥ 140 characters; spam checks (`contains_links`, `contains_phone_number`, `repeated_characters`, `low_character_diversity`); duplicate fingerprint across actors → `duplicate_content`.
- `CH-MATCH`: requires reference to an existing mission as well.

Verified actions award points and refresh the leaderboard; rejected actions are recorded as unverified with flags.

## 5. ML pipeline and serving parity

`src/ml/generator.py` → synthetic CSVs → `src/ml/training.py` → `artifacts/*.joblib` + `metrics.json` + `oof_*.csv`. `src/ml/registry.py` rebuilds the exact feature frames used in training (`features.py`) at inference time, including text TF-IDF + SVD for stall, and clips numeric fraud inputs to training support.

| Model | Artifacts | Serving latency (measured, CPU) |
|---|---|---|
| Stall | `stall_lgbm.joblib`, `text_svd.joblib` | ~3–5 ms per pet; feed batch uses a single vectorised call |
| Funding + optimizer | `funding_clf.joblib` (soft-voting logistic + LightGBM) | ~30–50 ms for 99-goal curve and counterfactuals |
| Donor | `donor_clf.joblib`, `donor_amount_reg.joblib` | ~40–60 ms per digest batch |
| Fraud Shield | `fraud_clf.joblib`, `fraud_iforest.joblib`, `fraud_thresholds.joblib` | ~80–100 ms per application |

The economics monthly cost multiplies these measured latencies by transparent calls-per-user assumptions and a 3× headroom factor, then by a RM 0.041/vCPU-hour rate. Total inference cost stays below one sen per 1,000 users per month.

## 6. Money accounting

Ledger buckets: `escrow`, `platform`, `rescue_pool`, `sponsor_pool`, `rescuer_payouts`, `refunds`.

- **Donation cleared:** `escrow in amount`; payment simulated with tip (2% of amount when opted in), tip booked to `platform in`.
- **Mission funded:** `escrow out released`; `platform in 5% × released`; `rescuer_payouts in 95% × released` and immediately `rescuer_payouts out 95% × released` (simulated payout row).
- **FurKeep:** `rescue_pool in 3`, `platform in 2`; then `rescue_pool out 3`, `escrow in 3` for the allocated mission (simulated grant), which can fund a mission and trigger release.
- **Expiry settlement:** `escrow out raised`, `refunds in raised`.
- **Sponsor pool:** modelled in economics as RM 500 × 85% released to missions and 15% sponsor fee to platform.

`GET /api/admin/economics` turns these flows into a per-1,000-active-user monthly P&L, accepts edited assumptions within validated ranges, recomputes cost scenarios, and optionally runs the Monte Carlo simulation. All money is simulated; no real payment processor is contacted.

## 7. Security and anti-abuse controls

| Control | Implementation |
|---|---|
| Form nonces | `security.issue_nonce(form)` returns an HMAC-signed token `nonce.issued_ms.sig`; `verify_nonce` checks signature (form-bound), TTL (2 h), dwell time (`PAWPULSE_MIN_DWELL_MS`, default 900 ms), single use; too-fast and wrong-form attempts do not consume the token |
| Honeypot | Hidden `website` field; any non-empty value → 403 `honeypot` |
| Rate limits | In-memory fixed-window limiter keyed per client or actor; donate 6/60 s, analyze 20/60 s, publish 10/60 s, challenges 12/60 s client + 8/60 s actor, premium 5/60 s; 429 with `Retry-After` |
| Idempotency | Client-generated `idempotency_key`; replay by same client returns original result before consuming a new nonce; key reuse across clients → 409 |
| Input validation | Explicit server-side validators return 422 `{field, message}`; body capped at 64 KiB → 413; non-object JSON → 400 |
| Bot-filtered community | Links, phone numbers, repeated characters, low diversity, duplicate content fingerprint, duplicate daily action |
| Fraud gating | Studio publishes above thresholds never reach the public feed; held donations never touch escrow until approved |
| Admin gate | Set `PAWPULSE_ADMIN_KEY` to require `X-Admin-Key` on every `/api/admin/*` route |
| Transport & data | No third-party scripts, no external fonts/CDNs, SQLite parameterised queries, runtime DB excluded from git and Docker image |

## 8. Failure modes and limits

- SQLite and in-memory nonces/rate limiter are single-process. For multi-instance deployment move to Postgres/Redis and share nonce state; the API shape does not change.
- Seeded funds and payments are simulated; a production gateway (FPX/card) and licensed escrow are required before real money.
- Models are trained on synthetic data calibrated to public statistics; refit on real opt-in outcomes before live use.
- `PAWPULSE_SECRET` is random per process unless provided; nonces issued before a restart with a different secret are rejected as `bad_token`.

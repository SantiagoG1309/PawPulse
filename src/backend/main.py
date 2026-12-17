"""PawPulse FastAPI application: JSON API + static single-page frontend."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, db, security, services
from .services import ApiError

logger = logging.getLogger("pawpulse")
logging.basicConfig(level=logging.INFO)
VERSION = "1.0.0"


def _read_json_sync(payload: bytes, max_bytes: int = 65_536) -> dict:
    if len(payload) > max_bytes:
        raise ApiError(413, "payload_too_large", "Request body is too large.")
    if not payload:
        return {}
    try:
        data = json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise ApiError(400, "invalid_json", "Request body must be valid JSON.")
    if not isinstance(data, dict):
        raise ApiError(400, "invalid_json", "Request body must be a JSON object.")
    return data


async def json_body(request: Request) -> dict:
    payload = await request.body()
    return _read_json_sync(payload)


def _require_admin(request: Request) -> None:
    key = os.environ.get("PAWPULSE_ADMIN_KEY", "")
    if key and request.headers.get("x-admin-key", "") != key:
        raise ApiError(
            401,
            "admin_key_required",
            "Set a valid X-Admin-Key header to use Ops endpoints.",
        )


def create_app(db_path: str | Path | None = None, seed: bool = True) -> FastAPI:
    app = FastAPI(
        title="PawPulse API",
        version=VERSION,
        description="AI-guided micro-fundraising for PetFinder.my rescuers, shelters and donors. "
        "Payments are simulated (Stripe/FPX test mode).",
    )
    path = Path(db_path) if db_path else config.db_path()
    app.state.db_path = path
    if seed:
        db.init_db(path, seed=True)

    def get_db(request: Request):
        conn = db.connect(request.app.state.db_path)
        try:
            yield conn
        finally:
            conn.close()

    # ---- error handlers ----------------------------------------------------
    @app.exception_handler(ApiError)
    async def api_error_handler(_: Request, exc: ApiError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code, "details": exc.details},
        )

    @app.exception_handler(security.BotCheckError)
    async def bot_error_handler(_: Request, exc: security.BotCheckError):
        return JSONResponse(
            status_code=403,
            content={"detail": exc.message, "code": exc.code, "details": {}},
        )

    @app.exception_handler(security.RateLimitError)
    async def rate_error_handler(_: Request, exc: security.RateLimitError):
        return JSONResponse(
            status_code=429,
            content={
                "detail": exc.message,
                "code": "rate_limited",
                "details": {"retry_after_seconds": exc.retry_after},
            },
            headers={"Retry-After": str(exc.retry_after)},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Invalid request parameters.",
                "code": "validation_error",
                "details": {},
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error.",
                "code": "server_error",
                "details": {"type": type(exc).__name__},
            },
        )

    # ---- public API --------------------------------------------------------
    @app.get("/api/health")
    def health(request: Request):
        try:
            conn = db.connect(request.app.state.db_path)
            missions = conn.execute("SELECT COUNT(*) AS c FROM missions").fetchone()[
                "c"
            ]
            conn.close()
            return {
                "status": "ok",
                "product": config.PRODUCT_NAME,
                "version": VERSION,
                "database": "ready",
                "missions_in_world": int(missions),
                "payments": "simulated_test_mode",
            }
        except Exception as exc:  # pragma: no cover
            return JSONResponse(
                status_code=503,
                content={"status": "error", "detail": type(exc).__name__},
            )

    @app.get("/health")
    def health_alias():
        return {"status": "ok", "service": "pawpulse"}

    @app.get("/api/security/nonce")
    def nonce(form: str = "donate"):
        return security.issue_nonce(form)

    @app.get("/api/overview")
    def overview(conn=Depends(get_db)):
        return services.get_overview(conn)

    @app.get("/api/metrics")
    def metrics():
        return services.public_metrics()

    @app.get("/api/feed")
    def feed(
        conn=Depends(get_db),
        species: int | None = None,
        state: str | None = None,
        status: str = "open",
        sort: str = "urgency",
        limit: int = 24,
        offset: int = 0,
        q: str | None = None,
    ):
        return services.get_feed(
            conn,
            species=species,
            state=state,
            status=status,
            sort=sort,
            limit=limit,
            offset=offset,
            q=q,
        )

    @app.get("/api/missions/{mission_id}")
    def mission_detail(mission_id: str, conn=Depends(get_db)):
        return services.get_mission(conn, mission_id[:24])

    @app.post("/api/studio/analyze")
    def studio_analyze(
        request: Request,
        payload: dict = Depends(json_body),
        conn=Depends(get_db),
    ):
        client_id = security.client_id_from_request(request, payload.get("client_id"))
        security.rate_limiter.check(f"analyze:{client_id}", limit=20, window_seconds=60)
        return services.analyze_campaign(conn, payload)

    @app.post("/api/missions")
    def create_mission(
        request: Request,
        payload: dict = Depends(json_body),
        conn=Depends(get_db),
    ):
        client_id = security.client_id_from_request(request, payload.get("client_id"))
        return services.create_mission(conn, payload, client_id)

    @app.post("/api/donations")
    def donate(
        request: Request,
        payload: dict = Depends(json_body),
        conn=Depends(get_db),
    ):
        client_id = security.client_id_from_request(request, payload.get("client_id"))
        return services.create_donation(conn, payload, client_id)

    @app.get("/api/donors")
    def donors():
        return {"donors": services.list_donors()}

    @app.get("/api/donors/{donor_id}/digest")
    def donor_digest(donor_id: str, conn=Depends(get_db)):
        return services.get_donor_digest(conn, donor_id[:16])

    @app.get("/api/challenges")
    def challenges(conn=Depends(get_db)):
        return services.list_challenges(conn)

    @app.post("/api/challenges/{challenge_id}/complete")
    def complete_challenge(
        challenge_id: str,
        request: Request,
        payload: dict = Depends(json_body),
        conn=Depends(get_db),
    ):
        client_id = security.client_id_from_request(request, payload.get("client_id"))
        return services.complete_challenge(conn, challenge_id[:24], payload, client_id)

    @app.get("/api/premium/plans")
    def premium_plans(conn=Depends(get_db)):
        return services.get_premium_info(conn)

    @app.post("/api/premium/subscribe")
    def premium_subscribe(
        request: Request,
        payload: dict = Depends(json_body),
        conn=Depends(get_db),
    ):
        client_id = security.client_id_from_request(request, payload.get("client_id"))
        return services.subscribe_premium(conn, payload, client_id)

    # ---- admin / Ops API (optional PAWPULSE_ADMIN_KEY gate) ----------------
    admin = [Depends(_require_admin)]

    @app.get("/api/admin/overview", dependencies=admin)
    def admin_overview(conn=Depends(get_db)):
        return services.admin_overview(conn)

    @app.get("/api/admin/applications", dependencies=admin)
    def admin_applications(status: str | None = None, conn=Depends(get_db)):
        return services.list_applications(conn, status=status)

    @app.post("/api/admin/applications/{app_id}/decision", dependencies=admin)
    def admin_application_decision(
        app_id: str, payload: dict = Depends(json_body), conn=Depends(get_db)
    ):
        return services.decide_application(
            conn, app_id[:40], payload.get("decision"), payload.get("note", "")
        )

    @app.get("/api/admin/donations", dependencies=admin)
    def admin_donations(status: str = "pending_review", conn=Depends(get_db)):
        return services.list_flagged_donations(conn, status=status)

    @app.post("/api/admin/donations/{donation_id}/decision", dependencies=admin)
    def admin_donation_decision(
        donation_id: int, payload: dict = Depends(json_body), conn=Depends(get_db)
    ):
        return services.decide_donation(conn, donation_id, payload.get("decision"))

    @app.get("/api/admin/ledger", dependencies=admin)
    def admin_ledger(limit: int = 80, conn=Depends(get_db)):
        return services.get_ledger(conn, limit=limit)

    @app.get("/api/admin/payouts", dependencies=admin)
    def admin_payouts(conn=Depends(get_db)):
        return services.get_payouts(conn)

    @app.post("/api/admin/settle-expired", dependencies=admin)
    def admin_settle(conn=Depends(get_db)):
        return services.settle_expired(conn)

    @app.get("/api/admin/economics", dependencies=admin)
    def admin_economics(
        request: Request,
        active_users: int = 1000,
        run_mc: bool = True,
        n_sims: int = 2000,
    ):
        keys = [
            "prompts_per_user_month",
            "donate_rate_per_exposure",
            "avg_gift_myr",
            "donation_tip_rate",
            "success_fee_rate",
            "furkeep_attach_rate",
            "furkeep_price_myr",
            "sponsor_pool_per_1000_users",
            "hosting_base_myr",
            "storage_per_user_myr",
            "notifications_per_user_myr",
            "trust_safety_per_user_myr",
            "inference_headroom_multiplier",
        ]
        params = {
            k: request.query_params.get(k)
            for k in keys
            if request.query_params.get(k) is not None
        }
        return services.get_economics(
            active_users=active_users, params=params, run_mc=run_mc, n_sims=n_sims
        )

    @app.get("/api/admin/telemetry", dependencies=admin)
    def admin_telemetry():
        return services.get_telemetry()

    # ---- static frontend ---------------------------------------------------
    static_dir = config.STATIC_DIR
    if static_dir.exists() and (static_dir / "index.html").exists():

        @app.get("/")
        def index():
            return FileResponse(static_dir / "index.html")

        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")

    return app


app = create_app()

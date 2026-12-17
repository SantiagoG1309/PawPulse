"""Double-entry style ledger helpers shared by seeding, donations, payouts and tests.

Buckets:
* ``escrow``            donations held for an open all-or-nothing mission
* ``platform``          success fees, donor tips, FurKeep platform share, sponsor fees
* ``rescue_pool``       FurKeep rescue share (RM 3 of RM 5) awaiting allocation
* ``sponsor_pool``      corporate sponsor commitments
* ``rescuer_payouts``   simulated payouts to verified rescuers
* ``refunds``           simulated refunds for expired missions
"""

from __future__ import annotations

from datetime import datetime, timezone

from . import config


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ledger_add(
    conn,
    bucket: str,
    direction: str,
    amount_myr: float,
    *,
    mission_id: str | None = None,
    ref: str | None = None,
    note: str = "",
    ts: str | None = None,
) -> int:
    if direction not in ("in", "out"):
        raise ValueError("direction must be 'in' or 'out'")
    amount = round(abs(float(amount_myr)), 2)
    cur = conn.execute(
        "INSERT INTO ledger(ts, bucket, direction, amount_myr, mission_id, ref, note) VALUES (?,?,?,?,?,?,?)",
        (ts or utcnow_iso(), bucket, direction, amount, mission_id, ref, note),
    )
    return int(cur.lastrowid)


def credit_mission(
    conn, mission_id: str, amount_myr: float, *, ref: str, note: str = ""
) -> dict:
    """Add cleared funds to a mission; release escrow when the goal is reached.

    All-or-nothing rule: a 5% success fee is retained only when the mission succeeds;
    the rescuer payout (95%) is recorded as a *simulated* bank transfer.
    """
    row = conn.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
    if row is None:
        raise KeyError(mission_id)
    if row["status"] != "open":
        raise ValueError(f"Mission {mission_id} is not open (status={row['status']})")
    amount = round(float(amount_myr), 2)
    new_raised = round(float(row["raised_myr"]) + amount, 2)
    goal = float(row["goal_myr"])
    now = utcnow_iso()
    funded = new_raised + 1e-6 >= goal
    if funded:
        fee = round(goal * config.PLATFORM_FEE_RATE, 2)
        payout = round(goal - fee, 2)
        conn.execute(
            "UPDATE missions SET raised_myr = ?, status = 'funded', funded_at = ?, released_myr = ? WHERE id = ?",
            (goal, now, goal, mission_id),
        )
        ledger_add(
            conn,
            "escrow",
            "out",
            goal,
            mission_id=mission_id,
            ref=ref,
            note="Escrow released to fully funded mission",
        )
        ledger_add(
            conn,
            "platform",
            "in",
            fee,
            mission_id=mission_id,
            ref=ref,
            note=f"{int(config.PLATFORM_FEE_RATE * 100)}% success fee on released funds",
        )
        ledger_add(
            conn,
            "rescuer_payouts",
            "in",
            payout,
            mission_id=mission_id,
            ref=ref,
            note=f"[SIMULATED PAYOUT] to {row['rescuer_name']} ({row['rescuer_id']})",
        )
        ledger_add(
            conn,
            "rescuer_payouts",
            "out",
            payout,
            mission_id=mission_id,
            ref=ref,
            note="[SIMULATED BANK TRANSFER] paid",
        )
        return {
            "funded": True,
            "raised_myr": goal,
            "released_myr": goal,
            "fee_myr": fee,
            "payout_myr": payout,
            "funded_at": now,
        }
    conn.execute(
        "UPDATE missions SET raised_myr = ? WHERE id = ?", (new_raised, mission_id)
    )
    return {
        "funded": False,
        "raised_myr": new_raised,
        "released_myr": 0.0,
        "fee_myr": 0.0,
        "payout_myr": 0.0,
        "funded_at": None,
    }


def bucket_totals(conn) -> dict:
    rows = conn.execute(
        "SELECT bucket, direction, SUM(amount_myr) AS total FROM ledger GROUP BY bucket, direction"
    ).fetchall()
    totals: dict[str, dict] = {}
    for r in rows:
        b = totals.setdefault(r["bucket"], {"in": 0.0, "out": 0.0, "balance": 0.0})
        b[r["direction"]] = round(float(r["total"] or 0), 2)
    for b in totals.values():
        b["balance"] = round(b["in"] - b["out"], 2)
    return totals

"""A pretend commerce system for local testing. It has its own database, really tracks refunds
and cancellations, and honours idempotency keys. It moves no real money.

    SANDBOX_API_KEY=... uv run uvicorn sandbox.server:create_app --factory --port 8100

Refunds on ORD-90003 succeed but answer too slowly, to demonstrate an UNKNOWN result.
"""

import os
import secrets
import sqlite3
import threading
import time
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from app.integrations.demo import DEMO_ORDERS

SLOW_ORDER = "ORD-90003"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    reference TEXT PRIMARY KEY, customer_email TEXT, status TEXT,
    total TEXT, refunded TEXT, currency TEXT);
CREATE TABLE IF NOT EXISTS operations (
    idempotency_key TEXT PRIMARY KEY, id TEXT, action TEXT, order_reference TEXT,
    amount TEXT, status TEXT, reason TEXT);
"""


def create_app(
    path: str | None = None, api_key: str | None = None, slow_seconds: float = 20
) -> FastAPI:
    api_key = api_key or os.environ["SANDBOX_API_KEY"]
    if path is None:
        folder = Path(__file__).resolve().parent.parent / ".devdb"
        folder.mkdir(exist_ok=True)
        path = str(folder / "sandbox.sqlite")
    db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    db.row_factory = sqlite3.Row
    lock = threading.Lock()
    db.executescript(_SCHEMA)
    db.executemany(
        "INSERT OR IGNORE INTO orders VALUES (?, ?, ?, ?, '0', ?)",
        [(o.reference, o.customer_email, o.status, str(o.total), o.currency) for o in DEMO_ORDERS],
    )

    def authorise(authorization: Annotated[str, Header()] = "") -> None:
        if not secrets.compare_digest(authorization.encode(), f"Bearer {api_key}".encode()):
            raise HTTPException(401)

    app = FastAPI(title="Sandbox commerce API", dependencies=[Depends(authorise)])

    def not_found() -> JSONResponse:
        return JSONResponse({"environment": "sandbox", "error": "not_found"}, 404)

    def find(table: str, column: str, value: str) -> sqlite3.Row | None:
        # Table and column are constants from this file, never request data.
        return db.execute(f"SELECT * FROM {table} WHERE {column} = ?", (value,)).fetchone()  # noqa: S608

    def describe(operation: sqlite3.Row) -> JSONResponse:
        body = {"environment": "sandbox", **dict(operation)}
        return JSONResponse(body, 409 if operation["status"] == "declined" else 200)

    @app.get("/v1/environment")
    def environment() -> dict:
        return {"environment": "sandbox"}

    @app.get("/v1/orders/{reference}")
    def get_order(reference: str) -> JSONResponse:
        with lock:
            order = find("orders", "reference", reference)
        if order is None:
            return not_found()
        cancelled = order["status"] == "cancelled"
        refundable = Decimal(order["total"]) - Decimal(order["refunded"])
        return JSONResponse(
            {
                "environment": "sandbox",
                **{k: order[k] for k in ("reference", "customer_email", "status", "total")},
                "refundable": "0" if cancelled else str(refundable),
                "currency": order["currency"],
                "can_cancel": order["status"] == "processing",
            }
        )

    @app.get("/v1/operations/{key}")
    def get_operation(key: str) -> JSONResponse:
        with lock:
            operation = find("operations", "idempotency_key", key)
        if operation is None:
            return not_found()
        return JSONResponse({"environment": "sandbox", **dict(operation)})

    def run(key: str, action: str, reference: str, amount: str | None) -> JSONResponse:
        with lock:
            existing = find("operations", "idempotency_key", key)
            if existing is not None:
                same = (existing["action"], existing["order_reference"], existing["amount"])
                if same != (action, reference, amount):
                    raise HTTPException(422, "Idempotency key reused for a different operation")
                return describe(existing)
            order = find("orders", "reference", reference)
            reason = _why_not(order, action, amount)
            if reason is None:
                if action == "refund":
                    refunded = Decimal(order["refunded"]) + Decimal(amount)
                    change = ("UPDATE orders SET refunded = ? WHERE reference = ?", str(refunded))
                else:
                    change = ("UPDATE orders SET status = ? WHERE reference = ?", "cancelled")
                db.execute("BEGIN")
                db.execute(change[0], (change[1], reference))
            else:
                db.execute("BEGIN")
            db.execute(
                "INSERT INTO operations VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    key,
                    f"SBX-{uuid.uuid4().hex[:12]}",
                    action,
                    reference,
                    amount,
                    "declined" if reason else "succeeded",
                    reason,
                ),
            )
            db.execute("COMMIT")
            result = describe(find("operations", "idempotency_key", key))
        if reference == SLOW_ORDER and reason is None:
            time.sleep(slow_seconds)  # done, but the caller will have given up waiting
        return result

    @app.post("/v1/refunds")
    async def refund(
        request: Request, idempotency_key: Annotated[str, Header(min_length=8)]
    ) -> JSONResponse:
        body = await request.json()
        return await _in_thread(
            run, idempotency_key, "refund", str(body["order_reference"]), str(body["amount"])
        )

    @app.post("/v1/cancellations")
    async def cancel(
        request: Request, idempotency_key: Annotated[str, Header(min_length=8)]
    ) -> JSONResponse:
        body = await request.json()
        return await _in_thread(
            run, idempotency_key, "cancel_order", str(body["order_reference"]), None
        )

    return app


async def _in_thread(function, *args):
    from starlette.concurrency import run_in_threadpool

    return await run_in_threadpool(function, *args)


def _why_not(order: sqlite3.Row | None, action: str, amount: str | None) -> str | None:
    if order is None:
        return "order_not_found"
    if action == "cancel_order":
        return None if order["status"] == "processing" else "order_cannot_be_cancelled"
    try:
        value = Decimal(amount)
    except InvalidOperation:
        return "invalid_amount"
    if order["status"] == "cancelled":
        return "order_cancelled"
    left = Decimal(order["total"]) - Decimal(order["refunded"])
    return None if value.is_finite() and 0 < value <= left else "amount_not_refundable"

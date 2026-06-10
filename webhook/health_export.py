"""
Health Auto Export webhook endpoint.
Phase 1: validates signature and logs payload; ingestion live in Phase 5.
"""
import hashlib
import hmac
import json
import logging
from datetime import datetime

from aiohttp import web
from config import config

logger = logging.getLogger(__name__)


def _verify_signature(body: bytes, signature: str) -> bool:
    if not config.health_webhook_secret:
        logger.debug("No webhook secret configured — allowing unauthenticated request")
        return True
    expected = hmac.new(
        config.health_webhook_secret.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature.removeprefix("sha256="))


def _parse_payload(payload: dict) -> dict[str, list]:
    """
    Extract weight and step records from Health Auto Export JSON shape:
    { "data": { "metrics": [ { "name": "body_mass"|"step_count", "data": [...] } ] } }
    Returns {"weights": [...], "steps": [...]}
    """
    weights, steps = [], []
    for metric in payload.get("data", {}).get("metrics", []):
        name = metric.get("name", "")
        for record in metric.get("data", []):
            try:
                qty = float(record["qty"])
                dt = datetime.strptime(record["date"][:19], "%Y-%m-%d %H:%M:%S")
            except (KeyError, ValueError):
                continue
            if name == "body_mass":
                weights.append({"datetime": dt, "weight_kg": qty})
            elif name == "step_count":
                steps.append({"date": dt.date(), "steps": int(qty)})
    return {"weights": weights, "steps": steps}


async def handle_health_export(request: web.Request) -> web.Response:
    body = await request.read()
    sig = request.headers.get("X-Signature", "")

    if not _verify_signature(body, sig):
        logger.warning("Health Export: invalid signature from %s", request.remote)
        return web.Response(status=401, text="Invalid signature")

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return web.Response(status=400, text="Invalid JSON")

    parsed = _parse_payload(payload)
    logger.info(
        "Health Export received — %d weight(s), %d step record(s). "
        "Ingestion live in Phase 5.",
        len(parsed["weights"]),
        len(parsed["steps"]),
    )

    # Phase 5: call db/queries to upsert records here
    return web.Response(status=200, text="OK")


def build_health_app() -> web.Application:
    app = web.Application()
    app.router.add_post("/webhook/health", handle_health_export)
    return app

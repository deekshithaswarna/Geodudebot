"""Tests for Health Auto Export webhook HMAC validation and payload parsing."""
import hashlib
import hmac
import json
import pytest
from webhook.health_export import _verify_signature, _parse_payload


# ---------------------------------------------------------------------------
# HMAC validation
# ---------------------------------------------------------------------------

SECRET = "test_secret_key"


def _sign(body: bytes, secret: str) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_valid_signature():
    body = b'{"data": {}}'
    sig = _sign(body, SECRET)
    # Temporarily monkeypatch the config secret
    from config import config
    original = config.health_webhook_secret
    config.__dict__["health_webhook_secret"] = SECRET
    try:
        assert _verify_signature(body, sig) is True
    finally:
        config.__dict__["health_webhook_secret"] = original


def test_invalid_signature():
    body = b'{"data": {}}'
    from config import config
    original = config.health_webhook_secret
    config.__dict__["health_webhook_secret"] = SECRET
    try:
        assert _verify_signature(body, "bad_sig") is False
    finally:
        config.__dict__["health_webhook_secret"] = original


def test_no_secret_configured_allows_all():
    from config import config
    original = config.health_webhook_secret
    config.__dict__["health_webhook_secret"] = ""
    try:
        assert _verify_signature(b"anything", "") is True
        assert _verify_signature(b"anything", "wrong") is True
    finally:
        config.__dict__["health_webhook_secret"] = original


def test_signature_with_sha256_prefix():
    body = b'{"data": {}}'
    sig = "sha256=" + _sign(body, SECRET)
    from config import config
    original = config.health_webhook_secret
    config.__dict__["health_webhook_secret"] = SECRET
    try:
        assert _verify_signature(body, sig) is True
    finally:
        config.__dict__["health_webhook_secret"] = original


# ---------------------------------------------------------------------------
# Payload parsing
# ---------------------------------------------------------------------------

SAMPLE_PAYLOAD = {
    "data": {
        "metrics": [
            {
                "name": "body_mass",
                "units": "kg",
                "data": [
                    {"date": "2026-06-09 07:14:23 +0100", "qty": 72.4},
                    {"date": "2026-06-10 07:20:00 +0100", "qty": 72.1},
                ],
            },
            {
                "name": "step_count",
                "units": "count",
                "data": [
                    {"date": "2026-06-08 23:59:00 +0100", "qty": 9432},
                ],
            },
        ]
    }
}


def test_parse_weights():
    result = _parse_payload(SAMPLE_PAYLOAD)
    assert len(result["weights"]) == 2
    assert result["weights"][0]["weight_kg"] == pytest.approx(72.4)
    assert result["weights"][1]["weight_kg"] == pytest.approx(72.1)


def test_parse_steps():
    result = _parse_payload(SAMPLE_PAYLOAD)
    assert len(result["steps"]) == 1
    assert result["steps"][0]["steps"] == 9432


def test_parse_empty_payload():
    result = _parse_payload({})
    assert result == {"weights": [], "steps": []}


def test_parse_malformed_record_skipped():
    payload = {
        "data": {
            "metrics": [{
                "name": "body_mass",
                "data": [
                    {"date": "bad-date", "qty": 72.0},
                    {"date": "2026-06-09 07:14:23 +0100", "qty": 71.5},
                ],
            }]
        }
    }
    result = _parse_payload(payload)
    # Malformed record skipped, valid one parsed
    assert len(result["weights"]) == 1
    assert result["weights"][0]["weight_kg"] == pytest.approx(71.5)


def test_parse_unknown_metric_ignored():
    payload = {
        "data": {
            "metrics": [{
                "name": "heart_rate",
                "data": [{"date": "2026-06-09 08:00:00 +0100", "qty": 62}],
            }]
        }
    }
    result = _parse_payload(payload)
    assert result["weights"] == []
    assert result["steps"] == []

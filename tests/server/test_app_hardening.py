"""Unit tests for server hardening that run without a Postgres instance."""

from __future__ import annotations

import builtins
import json
import logging
import sys
from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest

fastapi = pytest.importorskip("fastapi")
psycopg = pytest.importorskip("psycopg")

from fastapi.testclient import TestClient  # noqa: E402

from groundtruth_review.server import app as server_app  # noqa: E402
from groundtruth_review.server import db  # noqa: E402
from groundtruth_review.server.models import FindingEntry, FindingPayload, IngestRequest  # noqa: E402


def _sample_payload(**overrides) -> dict:
    payload = {
        "platform": "github",
        "repo": "acme/widgets",
        "pr_number": "42",
        "base_sha": "a" * 40,
        "head_sha": "b" * 40,
        "started_at": "2026-09-26T10:00:00Z",
        "finished_at": "2026-09-26T10:00:05Z",
        "outcome": {
            "findings": [
                {
                    "file": "app.py",
                    "line": 10,
                    "category": "correctness",
                    "severity": "high",
                    "title": "Null deref",
                    "quoted_code": "x.foo()",
                    "confidence": 0.9,
                    "fingerprint": "fp-1",
                    "explanation": "x may be None here",
                    "suggested_fix": "if x is not None: x.foo()",
                    "future_extra_field": "ignored_or_raw",
                }
            ],
            "dropped": [],
            "model": "claude-sonnet",
        },
    }
    payload.update(overrides)
    return payload


class _FakeCursor:
    def __init__(self, row=(1,)) -> None:
        self._row = row

    def execute(self, *_args, **_kwargs) -> None:
        return None

    def fetchone(self):
        return self._row

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class _FakeConn:
    def cursor(self):
        return _FakeCursor()

    def commit(self) -> None:
        return None

    def close(self) -> None:
        return None


@pytest.fixture
def mock_db_env(monkeypatch):
    """Patch DB lifecycle and operations so FastAPI endpoints run without Postgres."""
    fake_conn = _FakeConn()
    pool_calls = {"init": 0, "close": 0}

    def fake_init_pool(*, min_size=None, max_size=None):
        pool_calls["init"] += 1
        return MagicMock()

    def fake_close_pool():
        pool_calls["close"] += 1

    @contextmanager
    def fake_get_conn():
        yield fake_conn

    monkeypatch.setattr(db, "init_pool", fake_init_pool)
    monkeypatch.setattr(db, "close_pool", fake_close_pool)
    monkeypatch.setattr(db, "init_db", lambda conn: None)
    monkeypatch.setattr(db, "get_conn", fake_get_conn)
    monkeypatch.setattr(db, "ingest_review", lambda conn, req: db.Ingested(review_id=99, feedback_recorded=0))
    monkeypatch.setattr(
        db,
        "repo_stats",
        lambda conn, repo, days: {
            "repo": repo,
            "days": days,
            "reviews": {"total": 0, "incomplete": 0},
            "findings": {"posted": 0, "proven": 0, "dropped": {}},
            "by_category": {},
        },
    )
    return pool_calls


# ------------------------------------------------------------------ Fail-closed auth


def test_fail_closed_when_token_unset_on_all_protected_endpoints(monkeypatch, mock_db_env):
    monkeypatch.delenv("GROUNDTRUTH_INGEST_TOKEN", raising=False)
    monkeypatch.delenv("GROUNDTRUTH_ALLOW_UNAUTHENTICATED", raising=False)

    with TestClient(server_app.app) as client:
        assert client.get("/healthz").status_code == 200

        for method, path, kwargs in [
            ("post", "/reviews", {"json": _sample_payload()}),
            ("get", "/stats", {"params": {"repo": "acme/widgets"}}),
            ("get", "/recommendations", {"params": {"repo": "acme/widgets"}}),
        ]:
            resp = getattr(client, method)(path, **kwargs)
            assert resp.status_code == 503
            assert "GROUNDTRUTH_INGEST_TOKEN is not configured" in resp.json()["detail"]

    assert mock_db_env["init"] == 1
    assert mock_db_env["close"] == 1


@pytest.mark.parametrize("truthy", ["1", "true", "TRUE", "yes", "Yes"])
def test_allow_unauthenticated_opt_in_permits_requests_and_logs_loud_warning(
    monkeypatch, mock_db_env, caplog, truthy
):
    monkeypatch.delenv("GROUNDTRUTH_INGEST_TOKEN", raising=False)
    monkeypatch.setenv("GROUNDTRUTH_ALLOW_UNAUTHENTICATED", truthy)

    with caplog.at_level(logging.WARNING, logger="groundtruth_review.server.app"):
        with TestClient(server_app.app) as client:
            assert client.post("/reviews", json=_sample_payload()).status_code == 200
            assert client.get("/stats", params={"repo": "acme/widgets"}).status_code == 200
            assert client.get("/recommendations", params={"repo": "acme/widgets"}).status_code == 200

    assert any("SECURITY WARNING" in rec.getMessage() for rec in caplog.records)


@pytest.mark.parametrize("falsy", ["0", "false", "no", ""])
def test_allow_unauthenticated_falsy_values_still_fail_closed(monkeypatch, mock_db_env, falsy):
    monkeypatch.delenv("GROUNDTRUTH_INGEST_TOKEN", raising=False)
    monkeypatch.setenv("GROUNDTRUTH_ALLOW_UNAUTHENTICATED", falsy)

    with TestClient(server_app.app) as client:
        resp = client.post("/reviews", json=_sample_payload())
        assert resp.status_code == 503


def test_configured_token_is_enforced_even_if_allow_unauthenticated_is_set(monkeypatch, mock_db_env):
    monkeypatch.setenv("GROUNDTRUTH_INGEST_TOKEN", "top-secret-token")
    monkeypatch.setenv("GROUNDTRUTH_ALLOW_UNAUTHENTICATED", "1")

    with TestClient(server_app.app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.post("/reviews", json=_sample_payload()).status_code == 401
        assert client.get("/stats", params={"repo": "acme/widgets"}).status_code == 401
        assert client.get("/recommendations", params={"repo": "acme/widgets"}).status_code == 401
        assert (
            client.post(
                "/reviews",
                json=_sample_payload(),
                headers={"Authorization": "Bearer wrong"},
            ).status_code
            == 401
        )
        ok = client.post(
            "/reviews",
            json=_sample_payload(),
            headers={"Authorization": "Bearer top-secret-token"},
        )
        assert ok.status_code == 200
        assert ok.json() == {"status": "ok", "id": 99, "feedback_recorded": 0}


# ------------------------------------------------------------------ ConnectionPool


def test_connection_pool_uses_psycopg_pool_when_available(monkeypatch):
    fake_pool_instance = MagicMock()
    fake_conn = MagicMock()
    fake_pool_instance.connection.return_value.__enter__.return_value = fake_conn
    fake_pool_cls = MagicMock(return_value=fake_pool_instance)

    monkeypatch.setitem(sys.modules, "psycopg_pool", MagicMock(ConnectionPool=fake_pool_cls))

    pool = db.ConnectionPool("postgresql://user:pass@localhost/db", min_size=2, max_size=7)
    assert pool.is_pooled is True
    fake_pool_cls.assert_called_once_with(
        "postgresql://user:pass@localhost/db",
        min_size=2,
        max_size=7,
        open=True,
    )
    with pool.connection() as conn:
        assert conn is fake_conn
    pool.close()
    fake_pool_instance.close.assert_called_once()


def test_connection_pool_falls_back_gracefully_when_psycopg_pool_missing(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "psycopg_pool":
            raise ImportError("no psycopg_pool")
        return real_import(name, globals, locals, fromlist, level)

    fake_conn = MagicMock()
    connect_mock = MagicMock(return_value=fake_conn)
    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.setattr(db.psycopg, "connect", connect_mock)

    pool = db.ConnectionPool("postgresql://user:pass@localhost/db", min_size=1, max_size=4)
    assert pool.is_pooled is False
    with pool.connection() as conn:
        assert conn is fake_conn
    fake_conn.close.assert_called_once()
    pool.close()


def test_connection_pool_validates_bounds():
    with pytest.raises(ValueError):
        db.ConnectionPool("postgresql://x/y", min_size=0, max_size=5)
    with pytest.raises(ValueError):
        db.ConnectionPool("postgresql://x/y", min_size=5, max_size=2)


def test_lifespan_reads_pool_sizes_from_env_and_closes_on_shutdown(monkeypatch):
    monkeypatch.setenv("GROUNDTRUTH_DB_URL", "postgresql://user:pass@localhost/db")
    monkeypatch.setenv("GROUNDTRUTH_DB_POOL_MIN", "3")
    monkeypatch.setenv("GROUNDTRUTH_DB_POOL_MAX", "12")
    monkeypatch.setenv("GROUNDTRUTH_ALLOW_UNAUTHENTICATED", "1")

    fake_pool_instance = MagicMock()
    fake_conn = _FakeConn()
    fake_pool_instance.connection.return_value.__enter__.return_value = fake_conn
    fake_pool_cls = MagicMock(return_value=fake_pool_instance)

    monkeypatch.setitem(sys.modules, "psycopg_pool", MagicMock(ConnectionPool=fake_pool_cls))
    monkeypatch.setattr(db, "init_db", lambda conn: None)

    with TestClient(server_app.app) as client:
        assert client.get("/healthz").status_code == 200

    fake_pool_cls.assert_called_once_with(
        "postgresql://user:pass@localhost/db",
        min_size=3,
        max_size=12,
        open=True,
    )
    fake_pool_instance.close.assert_called_once()
    assert db._pool is None


# ------------------------------------------------------------------ Payload size & structured JSON logging


def test_payload_limit_rejects_large_content_length_with_413(monkeypatch, mock_db_env):
    monkeypatch.setenv("GROUNDTRUTH_ALLOW_UNAUTHENTICATED", "1")
    monkeypatch.setenv("GROUNDTRUTH_MAX_BODY_BYTES", "200")

    payload = _sample_payload()
    payload["outcome"]["summary"] = "x" * 500

    with TestClient(server_app.app) as client:
        resp = client.post("/reviews", json=payload)
        assert resp.status_code == 413
        assert "exceeds" in resp.json()["detail"]


def test_payload_limit_rejects_streaming_chunked_body_without_content_length(monkeypatch, mock_db_env):
    monkeypatch.setenv("GROUNDTRUTH_ALLOW_UNAUTHENTICATED", "1")
    monkeypatch.setenv("GROUNDTRUTH_MAX_BODY_BYTES", "120")

    body_bytes = json.dumps(_sample_payload()).encode("utf-8")
    assert len(body_bytes) > 120

    def chunk_iter():
        for i in range(0, len(body_bytes), 40):
            yield body_bytes[i : i + 40]

    with TestClient(server_app.app) as client:
        resp = client.post(
            "/reviews",
            content=chunk_iter(),
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == 413


def test_structured_json_access_logging_never_logs_secrets(monkeypatch, mock_db_env, caplog):
    secret = "super-secret-ingest-token-xyz"
    monkeypatch.setenv("GROUNDTRUTH_INGEST_TOKEN", secret)

    with caplog.at_level(logging.INFO, logger="groundtruth_review.server.app"):
        with TestClient(server_app.app) as client:
            r1 = client.post(
                "/reviews",
                json=_sample_payload(),
                headers={"Authorization": f"Bearer {secret}"},
            )
            assert r1.status_code == 200
            r2 = client.get("/stats", params={"repo": "acme/widgets"})
            assert r2.status_code == 401

    raw_messages = [rec.getMessage() for rec in caplog.records]
    assert all(secret not in msg for msg in raw_messages)

    json_entries = []
    for msg in raw_messages:
        if msg.startswith("{"):
            json_entries.append(json.loads(msg))

    assert len(json_entries) == 2
    ingest_log, stats_log = json_entries

    assert ingest_log["method"] == "POST"
    assert ingest_log["path"] == "/reviews"
    assert ingest_log["status"] == 200
    assert ingest_log["repo"] == "acme/widgets"
    assert ingest_log["review_id"] == 99
    assert isinstance(ingest_log["duration_ms"], float)
    assert "timestamp" in ingest_log

    assert stats_log["method"] == "GET"
    assert stats_log["path"] == "/stats"
    assert stats_log["status"] == 401
    assert "review_id" not in stats_log


# ------------------------------------------------------------------ Recommendations


def test_repo_recommendations_flags_high_fp_categories_only_above_min_samples(monkeypatch):
    monkeypatch.setattr(
        db,
        "repo_stats",
        lambda conn, repo, days: {
            "repo": repo,
            "days": days,
            "reviews": {"total": 25, "incomplete": 0},
            "findings": {"posted": 29, "proven": 3, "dropped": {}},
            "by_category": {
                "style": {"posted": 15, "thumbs_up": 1, "thumbs_down": 8, "resolved": 2},
                "correctness": {"posted": 10, "thumbs_up": 8, "thumbs_down": 1, "resolved": 7},
                "security": {"posted": 4, "thumbs_up": 0, "thumbs_down": 4, "resolved": 0},
            },
        },
    )

    result = db.repo_recommendations(
        MagicMock(),
        "acme/widgets",
        days=30,
        min_samples=10,
        high_fp_threshold=0.4,
    )

    assert result["insufficient_data"] is False
    assert result["status"] == "action_recommended"
    assert result["total_posted"] == 29

    assert result["by_category"]["style"]["thumbs_down_rate"] == pytest.approx(8 / 15, rel=1e-3)
    assert result["by_category"]["style"]["thumbs_up_rate"] == pytest.approx(1 / 15, rel=1e-3)
    assert result["by_category"]["style"]["sufficient_samples"] is True

    assert result["by_category"]["correctness"]["thumbs_down_rate"] == pytest.approx(0.1)
    assert result["by_category"]["security"]["sufficient_samples"] is False

    # Only 'style' has >= min_samples (10) AND thumbs_down_rate >= 0.4;
    # 'security' has 100% thumbs_down_rate but only 4 posted < min_samples.
    assert len(result["recommendations"]) == 1
    rec = result["recommendations"][0]
    assert rec["category"] == "style"
    assert "min_confidence" in rec["suggestion"]
    assert "dimensions" in rec["suggestion"]


def test_repo_recommendations_marks_insufficient_data_when_total_posted_is_small(monkeypatch):
    monkeypatch.setattr(
        db,
        "repo_stats",
        lambda conn, repo, days: {
            "repo": repo,
            "days": days,
            "reviews": {"total": 2, "incomplete": 0},
            "findings": {"posted": 3, "proven": 0, "dropped": {}},
            "by_category": {
                "style": {"posted": 3, "thumbs_up": 0, "thumbs_down": 3, "resolved": 0},
            },
        },
    )

    result = db.repo_recommendations(MagicMock(), "acme/widgets", days=30, min_samples=10)
    assert result["insufficient_data"] is True
    assert result["status"] == "insufficient_data"
    assert result["recommendations"] == []


def test_recommendations_endpoint_returns_db_recommendations(monkeypatch, mock_db_env):
    monkeypatch.setenv("GROUNDTRUTH_INGEST_TOKEN", "tok")
    monkeypatch.setattr(
        db,
        "repo_stats",
        lambda conn, repo, days: {
            "repo": repo,
            "days": days,
            "reviews": {"total": 12, "incomplete": 0},
            "findings": {"posted": 12, "proven": 0, "dropped": {}},
            "by_category": {
                "style": {"posted": 12, "thumbs_up": 1, "thumbs_down": 6, "resolved": 0},
            },
        },
    )

    with TestClient(server_app.app) as client:
        resp = client.get(
            "/recommendations",
            params={"repo": "acme/widgets", "days": 14, "min_samples": 10},
            headers={"Authorization": "Bearer tok"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["repo"] == "acme/widgets"
        assert data["days"] == 14
        assert data["min_samples"] == 10
        assert data["insufficient_data"] is False
        assert len(data["recommendations"]) == 1


# ------------------------------------------------------------------ Models


def test_finding_payload_accepts_explanation_suggested_fix_and_unknown_extras():
    assert FindingPayload is FindingEntry
    req = IngestRequest.model_validate(_sample_payload())
    finding = req.outcome.findings[0]
    assert finding.explanation == "x may be None here"
    assert finding.suggested_fix == "if x is not None: x.foo()"
    raw = json.loads(req.outcome.model_dump_json())
    assert raw["findings"][0]["future_extra_field"] == "ignored_or_raw"

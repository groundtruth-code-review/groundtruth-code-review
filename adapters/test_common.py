"""Tests for the text and the memory every adapter shares.

    python3 -m pytest adapters/test_common.py

Outside the main package's pytest run for the same reason the adapters are:
nothing here imports `groundtruth`.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from datetime import datetime, timezone

from common import (  # noqa: E402
    has_marker,
    inline_comment_body,
    maybe_ingest,
    parse_fingerprint_marker,
    parse_last_sha_marker,
    render_fingerprint_marker,
    render_last_sha_marker,
    render_summary,
    run_groundtruth_review,
    urlopen_with_retry,
)

FINDING = {
    "file": "invoice.py", "line": 2, "category": "correctness", "severity": "high",
    "title": "Discount can exceed 100%", "quoted_code": "    rate = sum(p.rate for p in promos)",
    "confidence": 0.86, "fingerprint": "abc123",
}


def test_summary_groups_findings_under_their_file():
    body = render_summary({"findings": [FINDING, {**FINDING, "file": "checkout.py", "line": 9}],
                           "dropped_count": 0, "model": "m", "estimated_cost_usd": 0.02})
    assert "`invoice.py`" in body and "`checkout.py`" in body
    assert body.count("| Severity | Line | Finding | Confidence |") == 2


def test_summary_survives_a_missing_model_and_cost():
    body = render_summary({"findings": [FINDING], "dropped_count": 0})
    assert has_marker(body)
    assert "Reviewed with" not in body


def test_a_proven_finding_says_it_was_checked_by_parsing():
    proven = {**FINDING, "proof": "Checked by parsing, not by a model: checkout.py:5 does not pass 'promos'"}
    assert "_Checked by parsing, not by a model: checkout.py:5 does not pass 'promos'_" in (
        inline_comment_body(proven)
    )


def test_a_model_proposed_finding_carries_no_proof_line():
    assert "Checked by parsing" not in inline_comment_body(FINDING)


def test_inline_body_keeps_the_quoted_code_in_a_fence():
    body = inline_comment_body(FINDING)
    assert body.startswith("**HIGH**")
    assert "```\n    rate = sum(p.rate for p in promos)\n```" in body


def test_fingerprints_round_trip_through_the_marker():
    body = render_summary({"findings": [FINDING], "fingerprints": ["a1", "b2"], "dropped_count": 0})
    assert parse_fingerprint_marker(body) == ["a1", "b2"]


def test_an_empty_fingerprint_list_writes_no_marker():
    assert render_fingerprint_marker([]) == ""
    assert parse_fingerprint_marker(render_summary({"findings": [], "dropped_count": 0})) == []


def test_seen_fingerprints_are_passed_to_the_cli():
    calls = {}

    def fake_run(cmd, capture_output, text):
        calls["cmd"] = cmd

        class R:
            returncode = 0
            stdout = '{"findings": [], "dropped_count": 0}'
            stderr = ""

        return R()

    import common
    original = common.subprocess.run
    common.subprocess.run = fake_run
    try:
        common.run_groundtruth_review("/ws", "base", "head", "openai/gpt-4o", ["abc123", "def456"])
    finally:
        common.subprocess.run = original

    cmd = calls["cmd"]
    assert cmd.count("--seen-fingerprint") == 2
    assert "abc123" in cmd and "def456" in cmd
    assert cmd[cmd.index("--model") + 1] == "openai/gpt-4o"


def test_a_failing_cli_run_raises_with_its_stderr():
    def fake_run(cmd, capture_output, text):
        class R:
            returncode = 1
            stdout = ""
            stderr = "error: no such ref"

        return R()

    import common
    original = common.subprocess.run
    common.subprocess.run = fake_run
    try:
        try:
            run_groundtruth_review("/ws", "base", "head", None)
        except RuntimeError as exc:
            assert "no such ref" in str(exc)
        else:
            raise AssertionError("a failed review must not pass silently")
    finally:
        common.subprocess.run = original


# --- an incomplete review must say so on the pull request -----------------

def test_a_failed_review_warns_instead_of_claiming_no_findings():
    body = render_summary({
        "findings": [], "dropped_count": 0,
        "review_incomplete": True, "review_calls": 3, "review_failures": 3,
    })
    assert "[!WARNING]" in body
    assert "did not run" in body
    assert "No findings survived the quality gate." not in body


def test_a_partially_failed_review_says_which_files_were_missed():
    body = render_summary({
        "findings": [FINDING], "dropped_count": 0,
        "review_incomplete": False, "review_calls": 5, "review_failures": 2,
    })
    assert "2 of 5 review calls failed" in body


def test_a_healthy_review_carries_no_warning():
    body = render_summary({"findings": [FINDING], "dropped_count": 0,
                           "review_incomplete": False, "review_failures": 0})
    assert "[!WARNING]" not in body


def _ingest_args(**overrides):
    args = dict(
        outcome={"findings": [FINDING], "dropped": [], "dropped_count": 0},
        platform="github", repo="acme/widgets", pr_number="7",
        base_sha="a" * 40, head_sha="b" * 40,
        started_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        finished_at=datetime(2026, 1, 1, 0, 0, 5, tzinfo=timezone.utc),
    )
    args.update(overrides)
    return args


def test_maybe_ingest_is_a_no_op_when_no_url_is_configured():
    import common
    calls = []
    original = common.urllib.request.urlopen
    common.urllib.request.urlopen = lambda *a, **k: calls.append((a, k))
    common.os.environ.pop("GROUNDTRUTH_INGEST_URL", None)
    try:
        maybe_ingest(**_ingest_args())
    finally:
        common.urllib.request.urlopen = original
    assert calls == []


def test_maybe_ingest_posts_the_outcome_wrapped_with_platform_context():
    import json as jsonlib

    import common
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(request, timeout=None):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    original = common.urllib.request.urlopen
    common.urllib.request.urlopen = fake_urlopen
    common.os.environ["GROUNDTRUTH_INGEST_URL"] = "https://ingest.example/reviews"
    common.os.environ["GROUNDTRUTH_INGEST_TOKEN"] = "s3cret"
    try:
        maybe_ingest(**_ingest_args())
    finally:
        common.urllib.request.urlopen = original
        common.os.environ.pop("GROUNDTRUTH_INGEST_URL", None)
        common.os.environ.pop("GROUNDTRUTH_INGEST_TOKEN", None)

    request = captured["request"]
    assert request.full_url == "https://ingest.example/reviews"
    assert request.get_header("Authorization") == "Bearer s3cret"
    body = jsonlib.loads(request.data)
    assert body["platform"] == "github"
    assert body["repo"] == "acme/widgets"
    assert body["outcome"]["findings"][0]["fingerprint"] == "abc123"


def test_maybe_ingest_swallows_a_failed_post_instead_of_raising():
    import common

    attempts = []

    def fake_urlopen(request, timeout=None):
        attempts.append(request.full_url)
        raise common.urllib.error.URLError("connection refused")

    original = common.urllib.request.urlopen
    original_sleep = common.time.sleep
    common.urllib.request.urlopen = fake_urlopen
    common.time.sleep = lambda _delay: None
    common.os.environ["GROUNDTRUTH_INGEST_URL"] = "https://ingest.example/reviews"
    try:
        maybe_ingest(**_ingest_args())  # must not raise
    finally:
        common.urllib.request.urlopen = original
        common.time.sleep = original_sleep
        common.os.environ.pop("GROUNDTRUTH_INGEST_URL", None)

    assert len(attempts) == 4


def test_an_inline_comment_carries_a_hidden_marker_naming_its_finding():
    from common import parse_finding_marker

    body = inline_comment_body(FINDING)
    assert parse_finding_marker(body) == "abc123"
    assert "groundtruth-review:finding" in body  # present in the text, invisible once rendered


def test_a_comment_that_is_not_ours_has_no_finding():
    from common import parse_finding_marker

    assert parse_finding_marker("looks good") is None
    assert parse_finding_marker("<!-- groundtruth-review:finding  -->") is None


def test_a_finding_without_a_fingerprint_gets_no_marker():
    without = {k: v for k, v in FINDING.items() if k != "fingerprint"}
    assert "groundtruth-review:finding" not in inline_comment_body(without)


def test_maybe_ingest_sends_the_feedback_it_was_given():
    import json as jsonlib

    import common
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(request, timeout=None):
        captured["body"] = jsonlib.loads(request.data)
        return FakeResponse()

    entry = {"fingerprint": "abc123", "kind": "reaction", "source": "github:-1", "count": 2}
    original = common.urllib.request.urlopen
    common.urllib.request.urlopen = fake_urlopen
    common.os.environ["GROUNDTRUTH_INGEST_URL"] = "https://ingest.example/reviews"
    try:
        maybe_ingest(**_ingest_args(feedback=[entry]))
        assert captured["body"]["feedback"] == [entry]
        maybe_ingest(**_ingest_args())
        assert captured["body"]["feedback"] == []  # always present, so the server needn't guess
    finally:
        common.urllib.request.urlopen = original
        common.os.environ.pop("GROUNDTRUTH_INGEST_URL", None)


# --- productionization features: retries, rich comments, last-sha, cost, policy ---


def test_urlopen_with_retry_respects_retry_after_on_429():
    import io
    import urllib.error
    import urllib.request

    sleeps = []
    calls = []

    class FakeResp:
        def read(self):
            return b"ok"

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def opener(req):
        calls.append(req.full_url)
        if len(calls) == 1:
            raise urllib.error.HTTPError(
                req.full_url, 429, "Too Many Requests", hdrs={"Retry-After": "4"}, fp=io.BytesIO(b"")
            )
        return FakeResp()

    req = urllib.request.Request("https://api.example/x")
    with urlopen_with_retry(req, opener=opener, max_retries=3, sleep=sleeps.append) as resp:
        assert resp.read() == b"ok"
    assert len(calls) == 2
    assert sleeps == [4.0]


def test_urlopen_with_retry_backs_off_exponentially_on_503_and_retries_urlerror():
    import io
    import urllib.error
    import urllib.request

    sleeps = []
    attempts = 0

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def opener(req):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise urllib.error.HTTPError(req.full_url, 503, "Unavailable", hdrs={}, fp=io.BytesIO(b""))
        if attempts == 2:
            raise urllib.error.URLError("temporary dns failure")
        return FakeResp()

    req = urllib.request.Request("https://api.example/y")
    with urlopen_with_retry(req, opener=opener, max_retries=3, base_delay=1.0, sleep=sleeps.append):
        pass
    assert attempts == 3
    assert len(sleeps) == 2
    assert 0.5 <= sleeps[0] <= 1.0
    assert 1.0 <= sleeps[1] <= 2.0


def test_urlopen_with_retry_does_not_retry_client_errors():
    import io
    import urllib.error
    import urllib.request

    for code in (400, 401, 404):
        sleeps = []
        calls = 0

        def opener(req, _code=code):
            nonlocal calls
            calls += 1
            raise urllib.error.HTTPError(req.full_url, _code, "err", hdrs={}, fp=io.BytesIO(b""))

        req = urllib.request.Request("https://api.example/z")
        try:
            urlopen_with_retry(req, opener=opener, max_retries=3, sleep=sleeps.append)
            raise AssertionError(f"expected HTTPError {code}")
        except urllib.error.HTTPError as exc:
            assert exc.code == code
        assert calls == 1
        assert sleeps == []


def test_inline_comment_body_renders_explanation_and_suggestion_preserving_backcompat():
    base = inline_comment_body(FINDING)
    assert "```suggestion" not in base
    assert base == inline_comment_body({**FINDING, "explanation": "", "suggested_fix": "  "})

    rich = inline_comment_body({
        **FINDING,
        "explanation": "Promotions stack linearly, so two 60% codes yield 120% off.",
        "suggested_fix": "    rate = min(1.0, sum(p.rate for p in promos))",
    })
    assert "Discount can exceed 100%\n\nPromotions stack linearly" in rich
    assert "```suggestion\n    rate = min(1.0, sum(p.rate for p in promos))\n```" in rich
    assert rich.index("Promotions stack linearly") < rich.index("```\n    rate")
    assert rich.index("```suggestion") > rich.index("```\n    rate")


def test_last_sha_marker_round_trips_through_summary():
    assert render_last_sha_marker("") == ""
    assert parse_last_sha_marker("no marker here") is None
    assert parse_last_sha_marker("<!-- groundtruth-review:last-sha abc") is None

    body = render_summary({
        "findings": [FINDING],
        "fingerprints": ["abc123"],
        "dropped_count": 0,
        "last_reviewed_sha": "deadbeef1234",
    })
    assert parse_last_sha_marker(body) == "deadbeef1234"
    assert parse_fingerprint_marker(body) == ["abc123"]

    no_changes = render_summary({
        "findings": [],
        "dropped_count": 0,
        "message": "no changes to review",
        "last_reviewed_sha": "cafe9999",
    })
    assert parse_last_sha_marker(no_changes) == "cafe9999"


def test_meta_line_prefers_actual_cost_over_estimated():
    with_actual = render_summary({
        "findings": [FINDING],
        "dropped_count": 0,
        "model": "m",
        "actual_cost_usd": 0.0123,
        "estimated_cost_usd": 0.0500,
    })
    assert "Reviewed with `m` · $0.0123." in with_actual
    assert "estimated" not in with_actual

    with_estimated_only = render_summary({
        "findings": [FINDING],
        "dropped_count": 0,
        "model": "m",
        "estimated_cost_usd": 0.0500,
    })
    assert "Reviewed with `m` · estimated $0.0500." in with_estimated_only


def test_run_groundtruth_review_passes_since_fail_on_and_handles_policy_exit_code():
    import common

    calls = {}

    def fake_run(cmd, capture_output, text):
        calls["cmd"] = cmd

        class R:
            returncode = 2
            stdout = '{"findings": [{"file": "a.py"}], "dropped_count": 0}'
            stderr = ""

        return R()

    original = common.subprocess.run
    common.subprocess.run = fake_run
    try:
        outcome = run_groundtruth_review(
            "/ws", "base", "head", None, ["fp1"],
            since_sha="prevsha", fail_on="high", extra_args=["--no-summary"],
        )
    finally:
        common.subprocess.run = original

    cmd = calls["cmd"]
    assert cmd[cmd.index("--since") + 1] == "prevsha"
    assert cmd[cmd.index("--fail-on") + 1] == "high"
    assert "--no-summary" in cmd
    assert outcome["_policy_failed"] is True
    assert outcome["findings"] == [{"file": "a.py"}]


def test_run_groundtruth_review_raises_on_exit_code_2_without_valid_json():
    import common

    def fake_run(cmd, capture_output, text):
        class R:
            returncode = 2
            stdout = "not json"
            stderr = "bad flag"

        return R()

    original = common.subprocess.run
    common.subprocess.run = fake_run
    try:
        try:
            run_groundtruth_review("/ws", "base", "head", None)
            raise AssertionError("expected RuntimeError")
        except RuntimeError as exc:
            assert "bad flag" in str(exc)
    finally:
        common.subprocess.run = original

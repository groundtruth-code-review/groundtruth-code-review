"""    python3 -m pytest adapters/bitbucket_cloud/test_bitbucket_publish.py"""

import base64
import importlib.util
import json
import sys
from pathlib import Path

# Each adapter has its own `publish.py`, so a plain `import publish` would
# resolve to whichever adapter's copy a pytest session imported first. Load
# this one by path, under its own module name, and the three suites stay
# independent of collection order.
_ADAPTER_DIR = Path(__file__).parent
sys.path.insert(0, str(_ADAPTER_DIR.parent))
_spec = importlib.util.spec_from_file_location("bitbucket_publish", _ADAPTER_DIR / "publish.py")
publish = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(publish)

API_ROOT = publish.API_ROOT
BitbucketApiError = publish.BitbucketApiError
BitbucketClient = publish.BitbucketClient
comment_payloads = publish.comment_payloads
find_previous_summary = publish.find_previous_summary
upsert_summary = publish.upsert_summary

FINDING = {
    "file": "invoice.py", "line": 2, "category": "correctness", "severity": "high",
    "title": "Discount can exceed 100%", "quoted_code": "    rate = sum(p.rate for p in promos)",
    "confidence": 0.86, "fingerprint": "abc123",
}
MARKED = {"id": 99, "content": {"raw": "<!-- groundtruth-review:summary -->\n## Groundtruth review"}}


class FakeOpener:
    def __init__(self, responses=None):
        self.requests = []
        self._responses = list(responses or [])

    def __call__(self, req):
        body = req.data.decode() if req.data else None
        self.requests.append((req.method, req.full_url, body, dict(req.headers)))
        payload = self._responses.pop(0) if self._responses else {}

        class Response:
            def read(self_inner):
                return json.dumps(payload).encode()

            def __enter__(self_inner):
                return self_inner

            def __exit__(self_inner, *args):
                return False

        return Response()


def _client(opener):
    return BitbucketClient(
        user="bot", app_password="secret", workspace_repo="team/app", opener=opener
    )


def test_an_inline_comment_anchors_to_the_new_side_line():
    payloads = comment_payloads({"findings": [FINDING]})
    assert payloads[0]["inline"] == {"path": "invoice.py", "to": 2}
    assert "Discount can exceed 100%" in payloads[0]["content"]["raw"]


def test_a_summary_comment_has_no_inline_anchor():
    opener = FakeOpener([{}])
    _client(opener).create_comment("5", {"content": {"raw": "summary"}})
    body = json.loads(opener.requests[0][2])
    assert "inline" not in body


def test_credentials_go_out_as_basic_auth():
    opener = FakeOpener([{"values": []}])
    _client(opener).list_comments("5")
    expected = base64.b64encode(b"bot:secret").decode()
    assert opener.requests[0][3]["Authorization"] == f"Basic {expected}"


def test_every_page_of_comments_is_read():
    # the summary comment can sit on any page of a busy pull request
    page_one = {"values": [{"id": 1, "content": {"raw": "chat"}}],
                "next": f"{API_ROOT}/repositories/team/app/pullrequests/5/comments?page=2"}
    page_two = {"values": [MARKED]}
    opener = FakeOpener([page_one, page_two])
    found = find_previous_summary(_client(opener), "5")
    assert found["id"] == 99
    assert len(opener.requests) == 2


def test_the_summary_is_edited_not_duplicated():
    opener = FakeOpener([{"values": [MARKED]}, {}])
    client = _client(opener)
    upsert_summary(client, "5", "new body")
    method, url, body, _ = opener.requests[1]
    assert method == "PUT"
    assert url.endswith("/comments/99")
    assert json.loads(body)["content"]["raw"] == "new body"


def test_a_first_run_creates_the_summary():
    opener = FakeOpener([{"values": []}, {}])
    upsert_summary(_client(opener), "5", "first body")
    assert [r[0] for r in opener.requests] == ["GET", "POST"]


def test_an_http_error_names_the_call():
    import urllib.error

    def failing(req):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)

    try:
        BitbucketClient("u", "p", "team/app", opener=failing).list_comments("5")
    except BitbucketApiError as exc:
        assert "401" in str(exc)
    else:
        raise AssertionError("an API failure must not pass silently")


# ------------------------------------------------ productionized Bitbucket features


def test_bitbucket_client_retries_on_502_with_injectable_sleep():
    import io
    import urllib.error

    sleeps = []
    calls = 0

    class FakeResp:
        def read(self):
            return json.dumps({"values": []}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def opener(req):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise urllib.error.HTTPError(
                req.full_url, 502, "Bad Gateway", hdrs={}, fp=io.BytesIO(b"")
            )
        return FakeResp()

    client = BitbucketClient(
        user="bot", app_password="secret", workspace_repo="team/app", opener=opener, sleep=sleeps.append
    )
    assert client.list_comments("5") == []
    assert calls == 2
    assert len(sleeps) == 1


def test_bitbucket_main_incremental_last_sha_and_policy_exit_code(monkeypatch):
    monkeypatch.setenv("GROUNDTRUTH_BITBUCKET_USER", "bot")
    monkeypatch.setenv("GROUNDTRUTH_BITBUCKET_APP_PASSWORD", "secret")
    monkeypatch.setenv("BITBUCKET_REPO_FULL_NAME", "team/app")
    monkeypatch.setenv("BITBUCKET_PR_ID", "5")
    monkeypatch.setenv("BITBUCKET_PR_DESTINATION_BRANCH", "main")
    monkeypatch.setenv("BITBUCKET_COMMIT", "head999")
    monkeypatch.setenv("GROUNDTRUTH_INCREMENTAL", "true")
    monkeypatch.setenv("GROUNDTRUTH_FAIL_ON", "medium")
    monkeypatch.delenv("GROUNDTRUTH_INGEST_URL", raising=False)

    prev_body = (
        "<!-- groundtruth-review:summary -->\n## Groundtruth review\n\n"
        "<!-- groundtruth-review:fingerprints oldfp -->\n"
        "<!-- groundtruth-review:last-sha prev111 -->"
    )
    api_calls = []

    class RecordingClient:
        def __init__(self, user, app_password, workspace_repo):
            pass

        def list_comments(self, pr_id):
            return [{"id": 99, "content": {"raw": prev_body}}]

        def update_comment(self, pr_id, comment_id, body):
            api_calls.append(("update_comment", pr_id, comment_id, body))
            return {"id": comment_id}

        def create_comment(self, pr_id, payload):
            api_calls.append(("create_comment", pr_id, payload["inline"]["to"]))
            return {"id": 100}

    review_calls = []

    def fake_review(workspace, base_sha, head_sha, model, seen_fingerprints, *, since_sha=None, fail_on=None):
        review_calls.append((base_sha, head_sha, seen_fingerprints, since_sha, fail_on))
        return {
            "findings": [FINDING],
            "fingerprints": ["abc123"],
            "dropped_count": 0,
            "_policy_failed": True,
        }

    monkeypatch.setattr(publish, "BitbucketClient", RecordingClient)
    monkeypatch.setattr(publish, "run_groundtruth_review", fake_review)

    rc = publish.main()
    assert rc == 2
    assert review_calls == [("origin/main", "head999", ["oldfp"], "prev111", "medium")]
    assert api_calls[0][0] == "update_comment"
    assert publish.parse_last_sha_marker(api_calls[0][3]) == "head999"
    assert api_calls[1] == ("create_comment", "5", 2)

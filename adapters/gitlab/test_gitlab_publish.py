"""    python3 -m pytest adapters/gitlab/test_gitlab_publish.py"""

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
_spec = importlib.util.spec_from_file_location("gitlab_publish", _ADAPTER_DIR / "publish.py")
publish = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(publish)

GitLabApiError = publish.GitLabApiError
GitLabClient = publish.GitLabClient
discussion_payloads = publish.discussion_payloads
find_previous_summary = publish.find_previous_summary
upsert_summary = publish.upsert_summary

FINDING = {
    "file": "invoice.py", "line": 2, "category": "correctness", "severity": "high",
    "title": "Discount can exceed 100%", "quoted_code": "    rate = sum(p.rate for p in promos)",
    "confidence": 0.86, "fingerprint": "abc123",
}


class FakeOpener:
    """Records requests and replays queued responses, so the client's URLs,
    methods and bodies are asserted without a network.
    """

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
    return GitLabClient(token="glpat-x", project_id="group/app", opener=opener)


def test_the_project_path_is_url_encoded():
    opener = FakeOpener([[]])
    _client(opener).list_notes("7")
    assert "/projects/group%2Fapp/merge_requests/7/notes" in opener.requests[0][1]


def test_a_discussion_carries_both_shas_and_the_line():
    payloads = discussion_payloads({"findings": [FINDING]}, base_sha="b1", head_sha="h9")
    assert len(payloads) == 1
    payload = payloads[0]
    assert payload["position[base_sha]"] == "b1"
    assert payload["position[head_sha]"] == "h9"
    assert payload["position[new_path]"] == "invoice.py"
    assert payload["position[new_line]"] == "2"
    assert "Discount can exceed 100%" in payload["body"]


def test_a_discussion_is_form_encoded_because_positions_are_bracketed_keys():
    opener = FakeOpener([{}])
    payload = discussion_payloads({"findings": [FINDING]}, "b1", "h9")[0]
    _client(opener).create_discussion("7", payload)
    method, url, body, headers = opener.requests[0]
    assert method == "POST"
    assert headers["Content-type"] == "application/x-www-form-urlencoded"
    assert "position%5Bnew_line%5D=2" in body


def test_no_findings_means_no_discussions():
    assert discussion_payloads({"findings": []}, "b", "h") == []


def test_the_summary_is_edited_not_duplicated():
    marked = {"id": 42, "body": "<!-- groundtruth-review:summary -->\n## Groundtruth review"}
    opener = FakeOpener([[{"id": 1, "body": "unrelated"}, marked], {}])
    client = _client(opener)
    previous = find_previous_summary(client, "7")
    assert previous["id"] == 42
    upsert_summary(client, "7", "new body", previous=previous)
    method, url, _, _ = opener.requests[1]
    assert method == "PUT"
    assert url.endswith("/notes/42")


def test_a_first_run_creates_the_summary():
    opener = FakeOpener([[{"id": 1, "body": "unrelated"}], {}])
    client = _client(opener)
    upsert_summary(client, "7", "first body")
    assert [r[0] for r in opener.requests] == ["GET", "POST"]


def test_the_token_goes_in_the_private_token_header():
    opener = FakeOpener([[]])
    _client(opener).list_notes("7")
    assert opener.requests[0][3]["Private-token"] == "glpat-x"


def test_an_http_error_names_the_call():
    import urllib.error

    def failing(req):
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

    try:
        GitLabClient(token="t", project_id="p", opener=failing).list_notes("7")
    except GitLabApiError as exc:
        assert "403" in str(exc)
    else:
        raise AssertionError("an API failure must not pass silently")


# ------------------------------------------------ reading what people did with our discussions


def test_a_long_note_list_is_read_in_full_not_just_the_first_page():
    page_one = [{"id": i, "body": "system note"} for i in range(100)]
    opener = FakeOpener([page_one, [{"id": 100, "body": "last"}]])
    notes = _client(opener).list_notes("7")
    assert len(notes) == 101 and notes[-1]["body"] == "last"
    assert [r[1].rsplit("?", 1)[1] for r in opener.requests] == ["per_page=100&page=1", "per_page=100&page=2"]


def _discussion(note_id, fingerprint, resolved=False, body=None):
    marker = f"<!-- groundtruth-review:finding {fingerprint} -->" if fingerprint else ""
    return {"notes": [{"id": note_id, "body": body or f"**HIGH**\n\nT\n\n{marker}", "resolved": resolved}]}


def test_thumbs_and_resolved_discussions_are_reported_per_finding():
    discussions = [_discussion(1, "fp-a"), _discussion(2, "fp-b", resolved=True)]
    opener = FakeOpener([
        discussions,
        [{"name": "thumbsdown"}, {"name": "thumbsdown"}, {"name": "heart"}],  # note 1's awards
        [{"name": "thumbsup"}],  # note 2's awards
    ])
    assert publish.collect_feedback(_client(opener), "7") == [
        {"fingerprint": "fp-a", "kind": "reaction", "source": "gitlab:thumbsdown", "count": 2},
        {"fingerprint": "fp-b", "kind": "reaction", "source": "gitlab:thumbsup", "count": 1},
        {"fingerprint": "fp-b", "kind": "resolved", "source": "gitlab:resolved", "count": 1},
    ]


def test_a_discussion_that_is_not_ours_is_not_feedback_and_costs_no_award_lookup():
    opener = FakeOpener([[_discussion(5, None, body="a person's thread")]])
    assert publish.collect_feedback(_client(opener), "7") == []
    assert len(opener.requests) == 1


def test_a_failure_reading_feedback_costs_the_report_not_the_review():
    class Failing:
        def __call__(self, req):
            raise publish.urllib.error.HTTPError(req.full_url, 403, "forbidden", {}, None)

    assert publish.collect_feedback(_client(Failing()), "7") == []


# ------------------------------------------------ productionized GitLab features


def test_gitlab_client_retries_on_503_with_injectable_sleep():
    import io
    import urllib.error

    sleeps = []
    calls = 0

    class FakeResp:
        def read(self):
            return b"[]"

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def opener(req):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise urllib.error.HTTPError(
                req.full_url, 503, "Unavailable", hdrs={"Retry-After": "1"}, fp=io.BytesIO(b"")
            )
        return FakeResp()

    client = GitLabClient(token="glpat-x", project_id="group/app", opener=opener, sleep=sleeps.append)
    assert client.list_notes("7") == []
    assert calls == 2
    assert sleeps == [1.0]


def test_gitlab_main_incremental_last_sha_and_policy_exit_code(monkeypatch):
    monkeypatch.setenv("GROUNDTRUTH_GITLAB_TOKEN", "glpat-x")
    monkeypatch.setenv("CI_PROJECT_ID", "42")
    monkeypatch.setenv("CI_MERGE_REQUEST_IID", "7")
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", "base000")
    monkeypatch.setenv("CI_COMMIT_SHA", "head999")
    monkeypatch.setenv("GROUNDTRUTH_INCREMENTAL", "true")
    monkeypatch.setenv("GROUNDTRUTH_FAIL_ON", "high")
    monkeypatch.delenv("GROUNDTRUTH_INGEST_URL", raising=False)

    prev_body = (
        "<!-- groundtruth-review:summary -->\n## Groundtruth review\n\n"
        "<!-- groundtruth-review:fingerprints oldfp -->\n"
        "<!-- groundtruth-review:last-sha prev111 -->"
    )
    api_calls = []

    class RecordingClient:
        def __init__(self, token, project_id, api_url):
            pass

        def list_notes(self, mr_iid):
            return [{"id": 42, "body": prev_body}]

        def update_note(self, mr_iid, note_id, body):
            api_calls.append(("update_note", mr_iid, note_id, body))
            return {"id": note_id}

        def create_discussion(self, mr_iid, payload):
            api_calls.append(("create_discussion", mr_iid, payload["position[new_line]"]))
            return {"id": "d1"}

    review_calls = []

    def fake_review(workspace, base_sha, head_sha, model, seen_fingerprints, *, since_sha=None, fail_on=None):
        review_calls.append((base_sha, head_sha, seen_fingerprints, since_sha, fail_on))
        return {
            "findings": [FINDING],
            "fingerprints": ["abc123"],
            "dropped_count": 0,
            "_policy_failed": True,
        }

    monkeypatch.setattr(publish, "GitLabClient", RecordingClient)
    monkeypatch.setattr(publish, "run_groundtruth_review", fake_review)

    rc = publish.main()
    assert rc == 2
    assert review_calls == [("base000", "head999", ["oldfp"], "prev111", "high")]
    assert api_calls[0][0] == "update_note"
    assert publish.parse_last_sha_marker(api_calls[0][3]) == "head999"
    assert api_calls[1] == ("create_discussion", "7", "2")

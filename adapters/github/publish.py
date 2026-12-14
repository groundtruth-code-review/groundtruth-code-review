#!/usr/bin/env python3
"""The GitHub front door: run the review, then post it to the pull request.

One upserted summary comment plus one inline comment per finding. The text
of both, and the fingerprint marker that remembers what was already posted,
live in `adapters/common.py` so that GitLab and Bitbucket say the same
things; what stays here is GitHub's API and nothing else.

Deliberately stdlib-only (no `requests`, no dependency on the `groundtruth`
package itself). This script speaks one API and reads the plain JSON
contract `groundtruth review --format json` prints; it needs to know nothing
about context engines or quality gates to do that.

`GitHubClient` and `main()` are the thin, mostly-untestable part that talks
to api.github.com, kept as small as possible on purpose.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common import (  # noqa: E402
    FINGERPRINT_PREFIX,
    SUMMARY_MARKER,
    env_flag,
    has_marker,
    inline_comment_body,
    maybe_ingest,
    parse_finding_marker,
    parse_fingerprint_marker,
    parse_last_sha_marker,
    render_fingerprint_marker,
    render_last_sha_marker,
    render_summary,
    run_groundtruth_review,
    urlopen_with_retry,
)

__all__ = [
    "FINGERPRINT_PREFIX",
    "SUMMARY_MARKER",
    "has_marker",
    "inline_comment_body",
    "parse_fingerprint_marker",
    "parse_last_sha_marker",
    "render_fingerprint_marker",
    "render_last_sha_marker",
    "render_summary",
    "run_groundtruth_review",
    "maybe_ingest",
    "parse_finding_marker",
    "collect_feedback",
    "auto_resolve_fixed_threads",
    "post_inline_comments",
    "GitHubClient",
    "GitHubApiError",
    "inline_comment_payloads",
    "find_previous_summary",
    "upsert_summary",
    "main",
]


def inline_comment_payloads(outcome: dict, commit_id: str) -> list[dict]:
    payloads = []
    for f in outcome.get("findings", []):
        payloads.append({
            "commit_id": commit_id,
            "path": f["file"],
            "line": f["line"],
            "body": inline_comment_body(f),
            "side": "RIGHT",
        })
    return payloads


class GitHubApiError(RuntimeError):
    pass


def _resolve_graphql_url(api_url: str) -> str:
    if api_url.endswith("/api/v3"):
        return f"{api_url[:-3]}/graphql"
    return f"{api_url}/graphql"


class GitHubClient:
    """Thin GitHub REST + GraphQL client with transient HTTP retry/backoff."""

    def __init__(
        self,
        token: str,
        repo: str,
        opener=urllib.request.urlopen,
        api_url: str | None = None,
        max_retries: int = 3,
        sleep=None,
    ):
        self.token = token
        self.repo = repo
        self._opener = opener
        raw_api_url = api_url if api_url is not None else os.environ.get("GITHUB_API_URL", "https://api.github.com")
        self.api_url = (raw_api_url or "https://api.github.com").strip().rstrip("/") or "https://api.github.com"
        self.graphql_url = _resolve_graphql_url(self.api_url)
        self._max_retries = max_retries
        self._sleep = sleep

    def _request(self, method: str, path: str, body: dict | None = None):
        url = self.graphql_url if path == "/graphql" else f"{self.api_url}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "User-Agent": "groundtruth-review-action",
            },
        )
        try:
            with urlopen_with_retry(
                req,
                opener=self._opener,
                max_retries=self._max_retries,
                sleep=self._sleep,
            ) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")
            raise GitHubApiError(f"{method} {path} -> {exc.code}: {detail}") from exc

    def _paginate(self, path: str, per_page: int = 100, max_pages: int = 10) -> list[dict]:
        """Every item, not just the first page. GitHub returns 30 by default, and
        a pull request with more comments than that would otherwise hide this
        action's own earlier summary from it -- so it would post a second one and
        forget which findings it had already said.
        """
        items: list[dict] = []
        joiner = "&" if "?" in path else "?"
        for page in range(1, max_pages + 1):
            batch = self._request("GET", f"{path}{joiner}per_page={per_page}&page={page}") or []
            items.extend(batch)
            if len(batch) < per_page:
                break
        return items

    def list_issue_comments(self, pr_number: int) -> list[dict]:
        return self._paginate(f"/repos/{self.repo}/issues/{pr_number}/comments")

    def list_review_comments(self, pr_number: int) -> list[dict]:
        return self._paginate(f"/repos/{self.repo}/pulls/{pr_number}/comments")

    def review_threads_by_comment_id(self, pr_number: int) -> dict[int, dict]:
        """Map each thread's first comment databaseId to thread metadata."""
        owner, name = self.repo.split("/", 1)
        query = (
            "query($owner:String!,$name:String!,$number:Int!,$after:String){"
            "repository(owner:$owner,name:$name){pullRequest(number:$number){"
            "reviewThreads(first:100,after:$after){pageInfo{hasNextPage endCursor} "
            "nodes{id isResolved path comments(first:1){nodes{databaseId}}}}}}}"
        )
        by_comment_id: dict[int, dict] = {}
        after = None
        for _ in range(10):
            reply = self._request(
                "POST",
                "/graphql",
                {
                    "query": query,
                    "variables": {"owner": owner, "name": name, "number": pr_number, "after": after},
                },
            ) or {}
            threads = (((reply.get("data") or {}).get("repository") or {}).get("pullRequest") or {}).get(
                "reviewThreads"
            )
            if not threads:
                break
            for node in threads.get("nodes", []):
                comments = (node.get("comments") or {}).get("nodes") or []
                first_id = comments[0].get("databaseId") if comments else None
                if first_id is not None:
                    by_comment_id[first_id] = {
                        "thread_id": node.get("id"),
                        "is_resolved": bool(node.get("isResolved")),
                        "first_comment_id": first_id,
                        "path": node.get("path"),
                    }
            page = threads.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                break
            after = page.get("endCursor")
        return by_comment_id

    def resolved_comment_ids(self, pr_number: int) -> set[int]:
        """Ids of the review comments whose thread has been marked resolved.

        Only GraphQL exposes this. The id returned for a thread's first comment is
        the same number the REST API uses, which is how the two are matched up.
        """
        return {
            cid
            for cid, info in self.review_threads_by_comment_id(pr_number).items()
            if info["is_resolved"]
        }

    def resolve_review_thread(self, thread_id: str) -> dict:
        mutation = "mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}"
        return self._request("POST", "/graphql", {"query": mutation, "variables": {"id": thread_id}})

    def create_issue_comment(self, pr_number: int, body: str) -> dict:
        return self._request("POST", f"/repos/{self.repo}/issues/{pr_number}/comments", {"body": body})

    def update_issue_comment(self, comment_id: int, body: str) -> dict:
        return self._request("PATCH", f"/repos/{self.repo}/issues/comments/{comment_id}", {"body": body})

    def create_review_comment(self, pr_number: int, payload: dict) -> dict:
        return self._request("POST", f"/repos/{self.repo}/pulls/{pr_number}/comments", payload)

    def create_pull_review(self, pr_number: int, commit_id: str, comments: list[dict]) -> dict:
        review_comments = [
            {
                "path": c["path"],
                "line": c["line"],
                "side": c.get("side", "RIGHT"),
                "body": c["body"],
            }
            for c in comments
        ]
        return self._request(
            "POST",
            f"/repos/{self.repo}/pulls/{pr_number}/reviews",
            {"commit_id": commit_id, "event": "COMMENT", "comments": review_comments},
        )


def collect_feedback(client: GitHubClient, pr_number: int) -> list[dict]:
    """What people did with this action's earlier inline comments: a thumbs up or
    down, or resolving the thread. Each entry is about one finding, by fingerprint.

    Best effort, and read-only: it never changes what is posted, and a failure to
    read it (a token without access, an API hiccup) costs this run's feedback
    report, not the review.
    """
    try:
        ours = [
            (parse_finding_marker(c.get("body", "")), c)
            for c in client.list_review_comments(pr_number)
        ]
        ours = [(fp, c) for fp, c in ours if fp]
        if not ours:
            return []
        resolved = client.resolved_comment_ids(pr_number)
    except GitHubApiError as exc:
        print(f"warning: could not read feedback on earlier comments: {exc}", file=sys.stderr)
        return []

    entries: list[dict] = []
    for fingerprint, comment in ours:
        reactions = comment.get("reactions") or {}
        for key in ("+1", "-1"):
            count = int(reactions.get(key) or 0)
            if count:
                entries.append(
                    {
                        "fingerprint": fingerprint,
                        "kind": "reaction",
                        "source": f"github:{key}",
                        "count": count,
                    }
                )
        if comment.get("id") in resolved:
            entries.append(
                {"fingerprint": fingerprint, "kind": "resolved", "source": "github:resolved", "count": 1}
            )
    return entries


def find_previous_summary(client: GitHubClient, pr_number: int) -> dict | None:
    """This action's own last summary comment on the pull request, if any."""
    existing = client.list_issue_comments(pr_number)
    return next((c for c in existing if has_marker(c.get("body", ""))), None)


def upsert_summary(
    client: GitHubClient, pr_number: int, body: str, previous: dict | None = None
) -> None:
    """`previous` is passed in when the caller already looked it up, so one
    run does not list every comment on the pull request twice.
    """
    marker_comment = previous if previous is not None else find_previous_summary(client, pr_number)
    if not marker_comment:
        client.create_issue_comment(pr_number, body)
        return

    try:
        client.update_issue_comment(marker_comment["id"], body)
    except GitHubApiError:
        # The comment we meant to edit is gone, locked, or on a resolved
        # thread. Posting a fresh one costs a duplicate summary; letting
        # this raise would cost the whole review, because the inline
        # comments are posted after this call.
        client.create_issue_comment(pr_number, body)


def post_inline_comments(
    client: GitHubClient, pr_number: int, commit_id: str, payloads: list[dict]
) -> None:
    """Post all inline findings as one batched PR review (1 notification),
    falling back to individual comments if the batch request is rejected.
    """
    if not payloads:
        return
    try:
        client.create_pull_review(pr_number, commit_id, payloads)
        return
    except GitHubApiError as exc:
        print(
            f"warning: batched review failed ({exc}); falling back to individual comments",
            file=sys.stderr,
        )
    for payload in payloads:
        try:
            client.create_review_comment(pr_number, payload)
        except GitHubApiError as exc:
            # One finding failing to post (e.g. its line isn't part of the
            # diff GitHub itself sees, which can happen after a force-push
            # race) shouldn't take down the whole review.
            print(f"warning: {exc}", file=sys.stderr)


def auto_resolve_fixed_threads(
    client: GitHubClient,
    pr_number: int,
    outcome: dict,
    *,
    touched_files: set[str] | None = None,
    incremental: bool = False,
) -> list[str]:
    """Best-effort: resolve earlier Groundtruth threads whose finding is gone on
    a file re-reviewed cleanly in this run. Never runs when the review failed
    or was incomplete, and never raises on API errors.
    """
    if outcome.get("review_incomplete") or outcome.get("review_failures", 0):
        return []

    if "reviewed_files" in outcome and outcome["reviewed_files"] is not None:
        eligible_paths: set[str] | None = set(outcome["reviewed_files"])
    elif touched_files is not None:
        eligible_paths = set(touched_files)
    elif incremental:
        return []
    else:
        eligible_paths = None

    active_fingerprints = {
        f["fingerprint"] for f in outcome.get("findings", []) if f.get("fingerprint")
    } | {
        d["fingerprint"]
        for d in outcome.get("dropped", [])
        if d.get("dropped_at") == "dedupe" and d.get("fingerprint")
    }

    try:
        ours = [
            (parse_finding_marker(c.get("body", "")), c)
            for c in client.list_review_comments(pr_number)
        ]
        candidates = [(fp, c) for fp, c in ours if fp and fp not in active_fingerprints]
        if not candidates:
            return []
        threads = client.review_threads_by_comment_id(pr_number)
        resolved_ids: list[str] = []
        seen_threads: set[str] = set()
        for _fp, comment in candidates:
            thread = threads.get(comment.get("id"))
            if not thread or thread["is_resolved"]:
                continue
            thread_id = thread.get("thread_id")
            if not thread_id or thread_id in seen_threads:
                continue
            path = thread.get("path") or comment.get("path")
            if eligible_paths is not None and path not in eligible_paths:
                continue
            client.resolve_review_thread(thread_id)
            seen_threads.add(thread_id)
            resolved_ids.append(thread_id)
        return resolved_ids
    except GitHubApiError as exc:
        print(f"warning: could not auto-resolve fixed threads: {exc}", file=sys.stderr)
        return []


def _git_changed_files(workspace: str, since_sha: str, head_sha: str) -> set[str] | None:
    try:
        result = subprocess.run(
            ["git", "-C", workspace, "diff", "--name-only", since_sha, head_sha],
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def main() -> int:
    event_path = os.environ["GITHUB_EVENT_PATH"]
    token = os.environ["GH_TOKEN"]
    repo = os.environ["GITHUB_REPOSITORY"]
    workspace = os.environ.get("GITHUB_WORKSPACE", ".")
    model = os.environ.get("GROUNDTRUTH_MODEL") or None
    fail_on = os.environ.get("GROUNDTRUTH_FAIL_ON") or None
    incremental = env_flag("GROUNDTRUTH_INCREMENTAL", default=False)
    auto_resolve = env_flag("GROUNDTRUTH_AUTO_RESOLVE", default=True)

    event = json.loads(Path(event_path).read_text())
    pr = event["pull_request"]
    base_sha = pr["base"]["sha"]
    head_sha = pr["head"]["sha"]
    pr_number = pr["number"]

    client = GitHubClient(token=token, repo=repo)

    # Read the memory before writing the review: findings already commented
    # on an earlier push are dropped by the gate instead of being posted a
    # second time. A fresh pull request simply has no marker to read.
    previous = find_previous_summary(client, pr_number)
    prev_body = previous.get("body", "") if previous else ""
    already_posted = parse_fingerprint_marker(prev_body) if previous else []
    last_sha = parse_last_sha_marker(prev_body) if previous else None

    started_at = datetime.now(timezone.utc)
    outcome = run_groundtruth_review(
        workspace,
        base_sha,
        head_sha,
        model,
        already_posted,
        since_sha=last_sha if incremental else None,
        fail_on=fail_on,
    )
    finished_at = datetime.now(timezone.utc)

    # Everything posted so far, so the next push reads one cumulative list
    # rather than only this run's findings.
    outcome["fingerprints"] = sorted(set(already_posted) | set(outcome.get("fingerprints", [])))
    if not outcome.get("review_incomplete"):
        outcome["last_reviewed_sha"] = head_sha
    elif last_sha:
        outcome["last_reviewed_sha"] = last_sha

    upsert_summary(client, pr_number, render_summary(outcome), previous=previous)

    post_inline_comments(
        client, pr_number, head_sha, inline_comment_payloads(outcome, commit_id=head_sha)
    )

    feedback = collect_feedback(client, pr_number) if os.environ.get("GROUNDTRUTH_INGEST_URL") else None

    if previous and auto_resolve:
        touched_files = (
            _git_changed_files(workspace, last_sha, head_sha)
            if "reviewed_files" not in outcome and incremental and last_sha
            else None
        )
        auto_resolve_fixed_threads(
            client, pr_number, outcome, touched_files=touched_files, incremental=incremental
        )

    maybe_ingest(
        outcome,
        platform="github",
        repo=repo,
        pr_number=str(pr_number),
        base_sha=base_sha,
        head_sha=head_sha,
        started_at=started_at,
        finished_at=finished_at,
        feedback=feedback,
    )

    return 2 if outcome.get("_policy_failed") else 0


if __name__ == "__main__":
    sys.exit(main())

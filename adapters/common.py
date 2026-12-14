"""What every SCM adapter shares: the review's own text and its memory.

Each adapter speaks exactly one API. What none of them should own is the
*content* — the summary comment's markdown, the hidden fingerprint marker
that carries the review's memory to the next push, the body of an inline
comment. Written per adapter, those would drift apart and a fix to one
would quietly skip the others.

Stdlib only, like the adapters themselves: this module never imports
`groundtruth`. An adapter's job is to move a diff in and comments out, and
it should keep running on nothing but a Python interpreter.
"""

from __future__ import annotations

import email.utils
import json
import os
import random
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

SUMMARY_MARKER = "<!-- groundtruth-review:summary -->"
FINGERPRINT_PREFIX = "<!-- groundtruth-review:fingerprints "
# On each inline comment: which finding it is about. A later run reads reactions and
# resolved threads off the pull request, and this is how it knows whose they are.
FINDING_PREFIX = "<!-- groundtruth-review:finding "
LAST_SHA_PREFIX = "<!-- groundtruth-review:last-sha "

ENV_INGEST_URL = "GROUNDTRUTH_INGEST_URL"
ENV_INGEST_TOKEN = "GROUNDTRUTH_INGEST_TOKEN"

RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


def env_flag(name: str, *, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _retry_after_seconds(exc: urllib.error.HTTPError, max_delay: float) -> float | None:
    headers = getattr(exc, "headers", None)
    if not headers:
        return None
    raw = headers.get("Retry-After")
    if raw is None and isinstance(headers, dict):
        for key, value in headers.items():
            if str(key).lower() == "retry-after":
                raw = value
                break
    if raw is None:
        return None
    raw_str = str(raw).strip()
    if not raw_str:
        return None
    try:
        return max(0.0, min(float(raw_str), max_delay))
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(raw_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        seconds = (dt - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, min(seconds, max_delay))
    except (TypeError, ValueError):
        return None


def urlopen_with_retry(
    request,
    *,
    timeout: float | None = None,
    opener=None,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    sleep=None,
):
    """Open `request` with exponential backoff + jitter on transient failures.

    Retries HTTP 429/500/502/503/504 (honoring ``Retry-After`` when present)
    and transient ``URLError``/``TimeoutError`` failures. Non-retryable HTTP
    errors (e.g. 400, 401, 403, 404, 422) are raised immediately.
    """
    open_fn = urllib.request.urlopen if opener is None else opener
    sleep_fn = time.sleep if sleep is None else sleep

    for attempt in range(max_retries + 1):
        try:
            if timeout is not None:
                return open_fn(request, timeout=timeout)
            return open_fn(request)
        except urllib.error.HTTPError as exc:
            if exc.code not in RETRYABLE_STATUS_CODES or attempt >= max_retries:
                raise
            delay = _retry_after_seconds(exc, max_delay)
            if delay is None:
                exp = min(max_delay, base_delay * (2**attempt))
                delay = exp * random.uniform(0.5, 1.0)
            sleep_fn(delay)
        except (urllib.error.URLError, TimeoutError):
            if attempt >= max_retries:
                raise
            exp = min(max_delay, base_delay * (2**attempt))
            sleep_fn(exp * random.uniform(0.5, 1.0))


def render_fingerprint_marker(fingerprints: list[str]) -> str:
    """The review's memory, carried in its own comment.

    A finding's fingerprint has to survive to the next push or the same
    comment gets posted again, and the cheapest durable store available to
    a stateless CI job is the comment it already upserts: an HTML comment is
    invisible in the rendered body, travels with the pull request, and needs
    no database, no cache and no credentials beyond the token already in
    hand. It is also honest about its limits — someone who deletes the
    summary comment resets the memory, which costs a duplicate comment and
    nothing worse.
    """
    if not fingerprints:
        return ""
    return FINGERPRINT_PREFIX + " ".join(sorted(fingerprints)) + " -->"


def parse_fingerprint_marker(comment_body: str) -> list[str]:
    """Read back what a previous run posted. Anything unparseable returns
    nothing, so a mangled comment means "no memory" rather than a crash.
    """
    body = comment_body or ""
    start = body.find(FINGERPRINT_PREFIX)
    if start == -1:
        return []
    end = body.find("-->", start)
    if end == -1:
        return []
    return body[start + len(FINGERPRINT_PREFIX):end].split()


def render_last_sha_marker(sha: str) -> str:
    """Remember the head SHA reviewed by this run in an invisible HTML comment."""
    cleaned = (sha or "").strip()
    if not cleaned:
        return ""
    return f"{LAST_SHA_PREFIX}{cleaned} -->"


def parse_last_sha_marker(comment_body: str) -> str | None:
    """Read back the last-reviewed SHA marker, or None if missing/malformed."""
    body = comment_body or ""
    start = body.find(LAST_SHA_PREFIX)
    if start == -1:
        return None
    end = body.find("-->", start)
    if end == -1:
        return None
    sha = body[start + len(LAST_SHA_PREFIX):end].strip()
    return sha or None


def _meta_line(outcome: dict) -> str:
    """Model and cost as one quiet line — useful, but not what a reviewer
    opening the PR is here to read.
    """
    bits = []
    if outcome.get("model"):
        bits.append(f"`{outcome['model']}`")
    actual_cost = outcome.get("actual_cost_usd")
    estimated_cost = outcome.get("estimated_cost_usd")
    if actual_cost is not None:
        bits.append(f"${actual_cost:.4f}")
    elif estimated_cost is not None:
        bits.append(f"estimated ${estimated_cost:.4f}")
    return " · ".join(bits)


def render_summary(outcome: dict) -> str:
    """One comment, scannable top to bottom: a count, then the findings
    grouped by file in the gate's own ranking order, then the quiet
    metadata. Grouping by file matters because that is how a reviewer reads
    a PR — three findings in one file is a different problem from one
    finding in three files.
    """
    findings = outcome.get("findings", [])
    lines = [SUMMARY_MARKER, "## Groundtruth review", ""]

    if outcome.get("message") and not findings:
        lines.append(outcome["message"])
        last_sha_marker = render_last_sha_marker(outcome.get("last_reviewed_sha") or "")
        if last_sha_marker:
            lines.extend(["", last_sha_marker])
        return "\n".join(lines)

    if outcome.get("review_incomplete"):
        lines.append(
            "> [!WARNING]\n"
            "> **The review did not run.** Every model call failed, so this is not a "
            "clean bill of health. Check the provider key, the model name and the "
            "provider's status, then re-run."
        )
        lines.append("")
    elif outcome.get("review_failures"):
        lines.append(
            f"> [!WARNING]\n"
            f"> {outcome['review_failures']} of {outcome.get('review_calls', 0)} review calls "
            f"failed, so some files in this pull request were not reviewed."
        )
        lines.append("")

    if not findings:
        lines.append(
            "The review did not complete, so nothing is reported here."
            if outcome.get("review_incomplete")
            else "No findings survived the quality gate."
        )
    else:
        count = len(findings)
        if outcome.get("summary"):
            lines.append(outcome["summary"])
            lines.append("")
        lines.append(f"**{count} verified finding{'s' if count != 1 else ''}**, grouped by file.")
        lines.append("")

        by_file: dict[str, list[dict]] = {}
        for f in findings:
            by_file.setdefault(f["file"], []).append(f)

        for path, group in by_file.items():
            lines.append(f"#### `{path}`")
            lines.append("")
            lines.append("| Severity | Line | Finding | Confidence |")
            lines.append("| --- | --- | --- | --- |")
            for f in group:
                lines.append(
                    f"| **{f['severity'].upper()}** | {f['line']} "
                    f"| {f['title']} <br><sub>{f['category']}</sub> "
                    f"| {f['confidence']:.2f} |"
                )
            lines.append("")
        lines.append("Every row also has its own inline comment on the line it names.")
        lines.append("")

    footer = []
    dropped = outcome.get("dropped_count", 0)
    if dropped:
        footer.append(f"{dropped} candidate finding(s) did not survive verification.")
    meta = _meta_line(outcome)
    if meta:
        footer.append(f"Reviewed with {meta}.")
    if footer:
        lines.append(f"<sub>{' '.join(footer)}</sub>")

    marker = render_fingerprint_marker(outcome.get("fingerprints", []))
    if marker:
        lines.extend(["", marker])

    last_sha_marker = render_last_sha_marker(outcome.get("last_reviewed_sha") or "")
    if last_sha_marker:
        lines.extend(["", last_sha_marker] if not marker else [last_sha_marker])

    return "\n".join(lines)


def render_finding_marker(fingerprint: str) -> str:
    return f"{FINDING_PREFIX}{fingerprint} -->"


def parse_finding_marker(comment_body: str) -> str | None:
    """The fingerprint an inline comment was posted for, or None if it isn't one of ours."""
    start = comment_body.find(FINDING_PREFIX)
    if start == -1:
        return None
    end = comment_body.find("-->", start)
    if end == -1:
        return None
    fingerprint = comment_body[start + len(FINDING_PREFIX) : end].strip()
    return fingerprint or None


def has_marker(comment_body: str) -> bool:
    return SUMMARY_MARKER in (comment_body or "")


def inline_comment_body(finding: dict) -> str:
    """The text of one comment on one line, identical on every platform.

    A fenced block rather than a blockquote, and the quote keeps its leading
    indentation: how deeply a line is nested is often part of what the
    finding is about. Only stray newlines and trailing spaces come off.
    """
    body = (
        f"**{finding['severity'].upper()}** \u00b7 {finding['category']} "
        f"\u00b7 confidence {finding['confidence']:.2f}\n\n"
        f"{finding['title']}"
    )
    explanation = (finding.get("explanation") or "").strip()
    if explanation:
        body += f"\n\n{explanation}"
    body += f"\n\n```\n{finding['quoted_code'].strip(chr(10)).rstrip()}\n```"
    suggested_fix = finding.get("suggested_fix")
    if suggested_fix is not None and suggested_fix.strip():
        body += f"\n\n```suggestion\n{suggested_fix.strip(chr(10)).rstrip()}\n```"
    # A finding the parser established says so, and says how. Readers can then
    # tell "a model thinks so" from "this is true of the code", which is the
    # difference between a comment worth weighing and one worth fixing.
    if finding.get("proof"):
        body += f"\n\n_{finding['proof']}_"
    if finding.get("fingerprint"):
        body += f"\n\n{render_finding_marker(finding['fingerprint'])}"
    return body


def run_groundtruth_review(
    workspace: str,
    base_sha: str,
    head_sha: str,
    model: str | None,
    seen_fingerprints: list[str] | None = None,
    since_sha: str | None = None,
    fail_on: str | None = None,
    extra_args: list[str] | None = None,
) -> dict:
    cmd = [
        "groundtruth", "review", "--repo", workspace,
        "--base", base_sha, "--head", head_sha, "--format", "json",
    ]
    if model:
        cmd += ["--model", model]
    for fingerprint in seen_fingerprints or []:
        cmd += ["--seen-fingerprint", fingerprint]
    if since_sha:
        cmd += ["--since", since_sha]
    if fail_on:
        cmd += ["--fail-on", fail_on]
    if extra_args:
        cmd += list(extra_args)
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0:
        return json.loads(result.stdout)
    if result.returncode == 2 and result.stdout.strip():
        try:
            outcome = json.loads(result.stdout)
        except json.JSONDecodeError:
            pass
        else:
            if isinstance(outcome, dict):
                outcome["_policy_failed"] = True
                return outcome
    raise RuntimeError(f"groundtruth review failed: {result.stderr.strip()}")


def maybe_ingest(
    outcome: dict,
    *,
    platform: str,
    repo: str,
    pr_number: str,
    base_sha: str,
    head_sha: str,
    started_at: datetime,
    finished_at: datetime,
    feedback: list[dict] | None = None,
) -> None:
    """POST `outcome` -- exactly what `run_groundtruth_review` returned --
    to the optional server-mode ingest endpoint (see
    docs/server-mode-design.md), if one is configured.

    A no-op when GROUNDTRUTH_INGEST_URL is unset, which is the default and
    the common case. By the time this runs the review has already posted
    to the pull request, so a failure here is logged and swallowed rather
    than raised: history is a nice-to-have this run should not fail over.
    """
    url = os.environ.get(ENV_INGEST_URL)
    if not url:
        return

    body = json.dumps(
        {
            "platform": platform,
            "repo": repo,
            "pr_number": pr_number,
            "base_sha": base_sha,
            "head_sha": head_sha,
            "started_at": started_at.isoformat(),
            "finished_at": finished_at.isoformat(),
            "outcome": outcome,
            "feedback": feedback or [],
        }
    ).encode("utf-8")

    headers = {"Content-Type": "application/json"}
    token = os.environ.get(ENV_INGEST_TOKEN)
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urlopen_with_retry(request, timeout=10):
            pass
    except Exception as exc:
        print(f"ingest_failed url={url} error={exc}", file=sys.stderr)



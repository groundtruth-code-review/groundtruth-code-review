"""The one LLM call that proposes candidate findings.

Deliberately the least-trusted module in the pipeline, and it should stay
that way: everything it returns is a *claim*, not a fact, until it clears
every stage of `quality_gate` — the hallucination check, the adversarial
skeptic pass, the fingerprint dedupe. If this module hallucinated constantly,
the gate would still catch every fabrication; that's the whole reason
"propose" and "verify" are two separate modules instead of one LLM call
trusted to do both.
"""

from __future__ import annotations

import inspect
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from .context_engine import (
    ContextBlock,
    DiffMap,
    FileDiff,
    Hunk,
    blocks_for_file,
    render_file_diff,
)
from .llm import LlmClient
from .quality_gate.models import Finding, Severity
from .redact import describe_error

logger = logging.getLogger(__name__)


@dataclass
class CallTally:
    """How many review calls were made, and how many of them failed.

    A failed call returns no findings, which on its own is indistinguishable
    from a file with nothing wrong in it. Without counting, a review whose
    every call failed -- a revoked key, a provider outage, a model that is
    rate-limiting -- reports "no findings" and reads as "your code is fine".
    That is the most expensive thing this tool could get wrong, because the
    reader has no reason to doubt it.
    """

    made: int = 0
    failed: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False, compare=False)

    def record_made(self) -> None:
        with self._lock:
            self.made += 1

    def record_failed(self) -> None:
        with self._lock:
            self.failed += 1

    @property
    def all_failed(self) -> bool:
        with self._lock:
            return self.made > 0 and self.failed == self.made


REVIEW_RESPONSE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "file": {"type": "string"},
                    "line": {"type": "integer"},
                    "category": {"type": "string"},
                    "severity": {
                        "type": "string",
                        "enum": ["high", "medium", "low", "info"],
                    },
                    "confidence": {"type": "number"},
                    "title": {"type": "string"},
                    "quoted_code": {"type": "string"},
                    "explanation": {"type": "string"},
                    "suggested_fix": {"type": ["string", "null"]},
                },
                "required": [
                    "file",
                    "line",
                    "category",
                    "severity",
                    "confidence",
                    "title",
                    "quoted_code",
                    "explanation",
                    "suggested_fix",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["findings"],
    "additionalProperties": False,
}

_REVIEW_SYSTEM_PROMPT = """\
You are a senior code reviewer. Find real problems in the CHANGED code shown
in <diff>. The <context> blocks (callers, related functions) are reference
material for checking contracts and conventions — they are NOT code under
review; never report a finding whose file/line isn't inside <diff>.

Check especially: contract mismatches (a function's signature changed but a
caller in <context> wasn't updated), logic errors, missing error handling,
resource handling, concurrency, security (injection, authz, hardcoded
secrets), and violations of conventions visible in <context>.

Rules:
- Every finding's "quoted_code" must be the EXACT text of a line that exists
  in <diff> (an added line) — not paraphrased, not reconstructed from memory.
- "file" and "line" must identify where in <diff> that quoted code appears.
- severity: "high" = wrong behavior/security/data loss; "medium" = likely bug
  or reliability gap; "low" = maintainability; "info" = worth knowing.
- confidence: 0.0-1.0, your own honest estimate — a second reviewer will
  independently check this finding before anyone sees it, so an inflated
  confidence doesn't make a weak finding stronger.
- explanation (optional): 1-2 concise sentences explaining why this is a real
  issue and what could go wrong.
- suggested_fix (optional): exact replacement code for the quoted lines if
  there is a clean drop-in fix, or null otherwise.
- "[redacted]" stands for a secret value that was removed before you saw the
  code. A secret hard-coded on an added line is a real finding; quote the line
  as shown. The placeholder itself is never a bug.
- If the code is fine, return an empty findings list. Do not invent problems
  to have something to say.

Review dimensions in scope for this pass: {dimensions}.

Reply with JSON: {{"findings": [{{"file": str, "line": int, "category": str,
"severity": "high"|"medium"|"low"|"info", "confidence": number,
"title": str, "quoted_code": str, "explanation": str,
"suggested_fix": str|null}}]}}.
"""


def system_prompt(
    dimensions: list[str] | None = None,
    rules_text: str | None = None,
) -> str:
    dims = dimensions or ["correctness", "security", "conventions"]
    prompt = _REVIEW_SYSTEM_PROMPT.format(dimensions=", ".join(dims))
    cleaned_rules = (rules_text or "").strip()
    if cleaned_rules:
        prompt = (
            f"{prompt}\n\n"
            "<repository_rules>\n"
            "Follow these repository-specific review rules and conventions:\n"
            f"{cleaned_rules}\n"
            "</repository_rules>"
        )
    return prompt


def _render_context(context_blocks: list[ContextBlock]) -> str:
    if not context_blocks:
        return "(no additional context — the diff is self-contained)"
    return "\n\n".join(f"### {block.label}\n{block.text}" for block in context_blocks)


def _parse_finding(item: dict) -> Finding | None:
    if not isinstance(item, dict):
        return None
    try:
        raw_explanation = item.get("explanation")
        explanation = str(raw_explanation).strip() if raw_explanation is not None else ""
        raw_fix = item.get("suggested_fix")
        if raw_fix is None or (isinstance(raw_fix, str) and not raw_fix.strip()):
            suggested_fix = None
        else:
            suggested_fix = str(raw_fix)
        return Finding(
            file=str(item["file"]),
            line=int(item["line"]),
            category=str(item["category"]),
            severity=Severity(str(item["severity"]).lower()),
            confidence=max(0.0, min(1.0, float(item["confidence"]))),
            title=str(item["title"]),
            quoted_code=str(item["quoted_code"]),
            explanation=explanation,
            suggested_fix=suggested_fix,
        )
    except (KeyError, ValueError, TypeError):
        # A malformed candidate is dropped, not fatal — one bad JSON object
        # in the response shouldn't cost every other finding in the batch.
        return None


def _log_prompt_size(
    llm: LlmClient, label: str, system: str, diff_text: str, context_text: str, user: str
) -> None:
    """Measure the ACTUAL prompt size sent per review call — not assumed
    from the configured token budget. Purely observational: this never
    changes what gets sent, and a measurement failure (a test double with no
    `estimate_cost`, say) must never break the real review underneath it.

    Why bother: `context_token_budget` says what `context_engine` is
    *allowed* to assemble, not what a call actually sends — the diff itself
    isn't budgeted at all today, and a limit on one half of a prompt says
    nothing about the combined total. Measuring first, before deciding
    whether either half needs a cap, is deliberate — the same "don't guess
    at prompt size, log it" discipline that surfaced a real bundling gap in
    the production system this project is modeled on.
    """
    try:
        diff_tokens = llm.estimate_cost(system="", user=diff_text).prompt_tokens
        context_tokens = llm.estimate_cost(system="", user=context_text).prompt_tokens
        combined_tokens = llm.estimate_cost(system=system, user=user).prompt_tokens
    except Exception:
        return
    logger.info(
        "review_call_prompt_size file=%s diff_tokens=%d context_tokens=%d combined_tokens=%d",
        label or "(unlabeled)", diff_tokens, context_tokens, combined_tokens,
    )


def _complete_review_json(
    llm: LlmClient,
    system: str,
    diff_text: str,
    context_text: str,
    has_context: bool,
) -> dict:
    """Call `llm.complete_json`, passing `json_schema` and `cache_context` when supported.

    Minimal test doubles implement only `complete_json(system, user)` with no
    keyword arguments; checking the signature keeps them working without
    sacrificing structured outputs or prompt caching on `LlmClient`.
    """
    full_user = f"<diff>\n{diff_text}\n</diff>\n\n<context>\n{context_text}\n</context>"
    try:
        sig = inspect.signature(llm.complete_json)
    except (TypeError, ValueError):
        return llm.complete_json(system, full_user)

    params = sig.parameters.values()
    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
    names = {p.name for p in params}
    accepts_schema = has_var_kw or "json_schema" in names
    accepts_cache = has_var_kw or "cache_context" in names

    if not accepts_schema and not accepts_cache:
        return llm.complete_json(system, full_user)

    kwargs: dict = {}
    if accepts_schema:
        kwargs["json_schema"] = REVIEW_RESPONSE_SCHEMA
    if accepts_cache and has_context:
        kwargs["cache_context"] = f"<context>\n{context_text}\n</context>"
        user = f"<diff>\n{diff_text}\n</diff>"
    else:
        user = full_user

    try:
        return llm.complete_json(system, user, **kwargs)
    except TypeError:
        return llm.complete_json(system, full_user)


def propose_findings(
    diff_text: str,
    context_blocks: list[ContextBlock],
    llm: LlmClient,
    dimensions: list[str] | None = None,
    label: str = "",
    tally: CallTally | None = None,
    rules_text: str | None = None,
) -> list[Finding]:
    """Ask the model to review `diff_text` and return whatever it proposes,
    parsed into `Finding`s. Returns `[]` on any failure (a broken call, a
    response that isn't valid JSON) — a failed review pass means "nothing to
    say this run," never a crash.

    `label` is only used for the prompt-size log line below — normally the
    file path being reviewed, so a size outlier in a big PR's logs can be
    traced back to which file caused it.
    """
    system = system_prompt(dimensions, rules_text=rules_text)
    context_text = _render_context(context_blocks)
    user = f"<diff>\n{diff_text}\n</diff>\n\n<context>\n{context_text}\n</context>"

    _log_prompt_size(llm, label, system, diff_text, context_text, user)

    if tally is not None:
        tally.record_made()

    try:
        raw = _complete_review_json(
            llm,
            system,
            diff_text,
            context_text,
            has_context=bool(context_blocks),
        )
    except Exception as exc:
        # Still "nothing to say this run" for the caller, but now it is
        # countable, so the run can tell the reader the difference between a
        # clean file and a call that never came back -- and the log says why,
        # which is the first thing anyone needs when every call fails.
        if tally is not None:
            tally.record_failed()
        logger.warning(
            "review_call_failed file=%s error=%s", label or "(unlabeled)", describe_error(exc)
        )
        return []

    items = raw.get("findings", []) if isinstance(raw, dict) else []
    findings = [_parse_finding(item) for item in items]
    return [f for f in findings if f is not None]


_CHARS_PER_TOKEN = 3.5  # same rough heuristic context_engine budgets with


def _hunk_tokens(hunk: Hunk) -> int:
    text = hunk.header + "\n" + "\n".join(hunk.lines)
    return max(1, int(len(text) / _CHARS_PER_TOKEN))


def hunk_groups(file_diff: FileDiff, max_tokens: int) -> list[list[Hunk]]:
    """Split one file's hunks into groups that each fit `max_tokens`.

    `context_token_budget` caps the context half of the prompt; nothing
    capped the diff half, so a single enormous file could still build a
    prompt far past any budget and quietly lose recall the same way a
    whole-PR call does. Splitting keeps every hunk in some call: the
    alternative, truncating the diff, would silently drop code from review
    and could hide the very change the bug is in.

    A hunk larger than the budget on its own still goes out alone rather
    than being cut in half — reviewing it whole is better than reviewing a
    fragment, and the size gets logged either way.
    """
    groups: list[list[Hunk]] = []
    current: list[Hunk] = []
    current_tokens = 0

    for hunk in file_diff.hunks:
        tokens = _hunk_tokens(hunk)
        if current and current_tokens + tokens > max_tokens:
            groups.append(current)
            current, current_tokens = [], 0
        current.append(hunk)
        current_tokens += tokens

    if current:
        groups.append(current)
    return groups


def propose_findings_for_diffmap(
    diffmap: DiffMap,
    context_blocks: list[ContextBlock],
    llm: LlmClient,
    dimensions: list[str] | None = None,
    max_diff_tokens_per_call: int | None = None,
    tally: CallTally | None = None,
    rules_text: str | None = None,
    max_workers: int = 1,
) -> list[Finding]:
    """The real entry point `cli.py` uses — one review call per changed
    file (or hunk group), not one call over the whole PR.

    Reviewing one file at a time keeps each individual call's *target*
    bounded regardless of overall PR size — file 15 gets the same quality of
    attention as file 1. Context blocks are scoped per file via
    `blocks_for_file` so each file receives only its own relevant callers,
    callees, and referenced types.

    When `max_workers > 1` and multiple file/hunk tasks exist, calls run
    concurrently while preserving deterministic finding order.
    """
    tasks: list[tuple[str, str, list[ContextBlock]]] = []
    for path, file_diff in diffmap.items():
        if not file_diff.hunks:
            continue
        file_blocks = blocks_for_file(context_blocks, path)
        groups = (
            [file_diff.hunks]
            if max_diff_tokens_per_call is None
            else hunk_groups(file_diff, max_diff_tokens_per_call)
        )
        for index, group in enumerate(groups):
            label = path if len(groups) == 1 else f"{path} (part {index + 1}/{len(groups)})"
            group_text = render_file_diff(path, file_diff, group)
            tasks.append((label, group_text, file_blocks))

    if not tasks:
        return []

    if max_workers > 1 and len(tasks) > 1:
        with ThreadPoolExecutor(max_workers=min(max_workers, len(tasks))) as pool:
            batches = list(
                pool.map(
                    lambda task: propose_findings(
                        task[1],
                        task[2],
                        llm,
                        dimensions,
                        label=task[0],
                        tally=tally,
                        rules_text=rules_text,
                    ),
                    tasks,
                )
            )
    else:
        batches = [
            propose_findings(
                group_text,
                file_blocks,
                llm,
                dimensions,
                label=label,
                tally=tally,
                rules_text=rules_text,
            )
            for label, group_text, file_blocks in tasks
        ]

    findings: list[Finding] = []
    for batch in batches:
        findings.extend(batch)
    return findings

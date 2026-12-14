"""Replay labeled pull requests through the pipeline and grade the result.

A review tool that cannot be measured is a review tool nobody can improve:
every prompt edit, model swap and gate threshold is otherwise judged by
reading a diff and feeling good about it. This harness turns that into four
numbers per case.

Each expected finding lands in exactly one bucket:

  caught          the pipeline posted it
  gated           the reviewer proposed it and a gate stage dropped it
  missed          the reviewer never proposed it at all

and every posted finding matching nothing expected is a false positive.

The distinction between *gated* and *missed* is the point of the whole
exercise. Both look like "the bot said nothing", and they have opposite
fixes: a gated finding means the gate is too strict (or the finding quoted
its evidence badly), a missed one means the review prompt or the context
never gave the model what it needed. A single catch-rate number hides which
of the two just got worse.

Cases carry recorded model responses, so the default run is offline,
deterministic and free — what CI needs. Pass real clients instead and the
same cases measure a live model, which is how two providers get compared on
your own bugs rather than on a public benchmark.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..context_engine import build_context, parse_diff
from ..proof import prove_signature_breaks
from ..quality_gate import (
    SKEPTIC_CALL_FAILED,
    DropStage,
    Finding,
    GateVerdict,
    line_in_changed_hunk,
    run_gate,
)
from ..reviewer import CallTally, propose_findings_for_diffmap

_LINE_TOLERANCE = 2  # a model may point at a neighbouring line of the same change


@dataclass(frozen=True)
class ExpectedFinding:
    """One labeled bug in a case. `title_contains` is optional: for most
    cases "something at this location" is the claim being tested, and
    demanding particular wording from a model would fail the harness on
    rephrasing rather than on substance.

    It accepts several keywords, any one of which counts. A single keyword
    is one phrasing among many: the first live run marked a correct
    cross-file finding wrong because the case wanted "checkout" and the
    model wrote "Missing argument in call to calculate_discount".
    """

    file: str
    line: int
    title_contains: tuple[str, ...] = ()
    # For a gate assertion: the stage that must do the rejecting. Without
    # it, a case built to prove the location check could "pass" because the
    # quote check rejected the finding first -- right outcome, wrong reason,
    # and the location check never tested at all.
    stage: str = ""
    explanation_contains: tuple[str, ...] = ()
    suggested_fix_contains: tuple[str, ...] = ()

    def __post_init__(self):
        # A bare string would otherwise be iterated one character at a time,
        # and "any character appears in the title" matches almost anything.
        for attr in ("title_contains", "explanation_contains", "suggested_fix_contains"):
            value = getattr(self, attr)
            if isinstance(value, str):
                value = (value,) if value else ()
            object.__setattr__(self, attr, tuple(k.lower() for k in value if k))

    def located_at(self, finding: Finding) -> bool:
        """Right file, line within tolerance -- whatever the wording."""
        return finding.file == self.file and abs(finding.line - self.line) <= _LINE_TOLERANCE

    def matches(self, finding: Finding) -> bool:
        if not self.located_at(finding):
            return False
        checks = (
            (self.title_contains, finding.title),
            (self.explanation_contains, finding.explanation),
            (self.suggested_fix_contains, finding.suggested_fix or ""),
        )
        for keywords, text in checks:
            if keywords and not any(keyword in text.lower() for keyword in keywords):
                return False
        return True


def _expected(items: list) -> tuple[ExpectedFinding, ...]:
    return tuple(
        ExpectedFinding(
            file=item["file"],
            line=int(item["line"]),
            title_contains=item.get("title_contains", ()),
            stage=item.get("stage", ""),
            explanation_contains=item.get("explanation_contains", item.get("explanation", ())),
            suggested_fix_contains=item.get("suggested_fix_contains", item.get("suggested_fix", ())),
        )
        for item in items
    )


@dataclass(frozen=True)
class EvalCase:
    name: str
    diff: str
    head_sources: dict[str, str]
    base_sources: dict[str, str] = field(default_factory=dict)
    expected_findings: tuple[ExpectedFinding, ...] = ()
    # Findings the reviewer is expected to propose and the gate is expected
    # to reject. Kept apart from `expected_findings` on purpose: a case that
    # exists to prove the gate works can never be "caught", so counting it
    # in the catch rate caps that rate below 1.0 for structural reasons and
    # makes --min-catch unusable as a CI gate.
    expect_gated: tuple[ExpectedFinding, ...] = ()
    recorded_review: dict | None = None
    recorded_skeptic: dict | list | None = None
    # "recall": a real bug a model should find -- runs offline and --live.
    # "pipeline": exercises the gate or context engine with a response
    # shaped to test it -- offline only, because a live model will not
    # reproduce the exact mistake the case was built around.
    track: str = "recall"
    about: str = ""

    @classmethod
    def from_dict(cls, data: dict, name: str = "") -> "EvalCase":
        recorded = data.get("recorded", {})
        return cls(
            name=data.get("name") or name,
            diff=data["diff"],
            head_sources=data.get("head_sources", {}),
            base_sources=data.get("base_sources", {}),
            expected_findings=_expected(data.get("expected_findings", [])),
            expect_gated=_expected(data.get("expect_gated", [])),
            recorded_review=recorded.get("review"),
            recorded_skeptic=recorded.get("skeptic"),
            track=data.get("track", "recall"),
            about=data.get("about", ""),
        )


@dataclass
class CaseResult:
    name: str
    caught: list[ExpectedFinding] = field(default_factory=list)
    # (expected, stage, what the verifier said) -- see `verifier_said`
    gated: list[tuple[ExpectedFinding, str, str]] = field(default_factory=list)
    # Caught findings the parser established. They are in `caught` too; this
    # says which of those say nothing about the model.
    proven: list[ExpectedFinding] = field(default_factory=list)
    missed: list[ExpectedFinding] = field(default_factory=list)
    false_positives: list[Finding] = field(default_factory=list)
    # assertions that the gate rejected something it was supposed to reject
    gate_held: list[ExpectedFinding] = field(default_factory=list)
    gate_leaked: list[ExpectedFinding] = field(default_factory=list)
    # the finding was never proposed, so the gate was never tested -- not
    # a pass. Counting it as "held" let a gate case succeed without the
    # gate ever seeing the thing it was supposed to reject.
    gate_unexercised: list[ExpectedFinding] = field(default_factory=list)
    gate_wrong_stage: list[tuple[ExpectedFinding, str]] = field(default_factory=list)
    # A failed review call returns no findings, which looks exactly like a
    # model that missed the bug. Offline that cannot happen; live it is the
    # first thing a missing key or a provider outage produces, and without
    # counting it the report would call it a 0% catch rate.
    review_calls: int = 0
    review_failures: int = 0
    # A finding in the right place whose wording matched no keyword. Still a
    # miss -- the grade stays conservative -- but not also a false positive:
    # one finding must not be penalized twice.
    near_misses: list[tuple[ExpectedFinding, str, str]] = field(default_factory=list)
    # Everything the gate rejected that matched no expectation. Without this
    # a "missed" bug is ambiguous: never proposed, or proposed and rejected
    # under a different title? Those have opposite fixes.
    other_drops: list[tuple[Finding, str, str, str]] = field(default_factory=list)
    posted_findings: list[Finding] = field(default_factory=list)

    @property
    def expected_total(self) -> int:
        return len(self.caught) + len(self.gated) + len(self.missed)


@dataclass
class EvalReport:
    cases: list[CaseResult] = field(default_factory=list)

    @property
    def expected_total(self) -> int:
        return sum(case.expected_total for case in self.cases)

    @property
    def caught_total(self) -> int:
        return sum(len(case.caught) for case in self.cases)

    @property
    def gated_total(self) -> int:
        return sum(len(case.gated) for case in self.cases)

    @property
    def proven_total(self) -> int:
        return sum(len(case.proven) for case in self.cases)

    @property
    def missed_total(self) -> int:
        return sum(len(case.missed) for case in self.cases)

    @property
    def false_positive_total(self) -> int:
        return sum(len(case.false_positives) for case in self.cases)

    @property
    def gate_held_total(self) -> int:
        return sum(len(case.gate_held) for case in self.cases)

    @property
    def near_miss_total(self) -> int:
        return sum(len(case.near_misses) for case in self.cases)

    @property
    def review_calls_total(self) -> int:
        return sum(case.review_calls for case in self.cases)

    @property
    def review_failures_total(self) -> int:
        return sum(case.review_failures for case in self.cases)

    @property
    def gate_wrong_stage_total(self) -> int:
        return sum(len(case.gate_wrong_stage) for case in self.cases)

    @property
    def gate_unexercised_total(self) -> int:
        return sum(len(case.gate_unexercised) for case in self.cases)

    @property
    def gate_leaked_total(self) -> int:
        """Findings the gate was supposed to reject and did not. Any number
        above zero is a gate regression, which is why it is reported on its
        own rather than folded into the false-positive count.
        """
        return sum(len(case.gate_leaked) for case in self.cases)

    @property
    def catch_rate(self) -> float:
        """Caught over expected. A suite with nothing expected scores 1.0
        rather than dividing by zero — no claims made, none broken.
        """
        if self.expected_total == 0:
            return 1.0
        return self.caught_total / self.expected_total

    @property
    def false_positive_rate(self) -> float:
        """False positives per expected finding, which can exceed 1.0 on a
        noisy run. Deliberately not "share of posted findings": that ratio
        improves when the bot posts *more* correct findings, so it would let
        new noise hide behind unrelated wins.
        """
        if self.expected_total == 0:
            return float(self.false_positive_total)
        return self.false_positive_total / self.expected_total


class RecordedLlm:
    """Replays recorded responses for one role. No network, no key, no
    variance between runs.

    A single dict answers every call. A list answers per finding: each entry
    is `{"match": "...", "response": {...}}`, and the first entry whose
    `match` appears in the prompt answers it. That is what lets one case
    hold a real bug and a nitpick in the same diff and have the skeptic
    judge them differently -- the most ordinary shape a real pull request
    has, and one a single shared response could not express. An entry with
    no `match` is the fallback.
    """

    def __init__(self, response: dict | list | None):
        self._response = response or {}
        self.calls = 0

    def complete_json(self, system: str, user: str) -> dict:
        self.calls += 1
        if isinstance(self._response, dict):
            return self._response
        fallback = {}
        for entry in self._response:
            match = entry.get("match")
            if match is None:
                fallback = entry.get("response", {})
            elif match in user:
                return entry.get("response", {})
        return fallback


def load_cases(path: Path | str) -> list[EvalCase]:
    """Load one `.json` case file, or every case in a directory, sorted by
    filename so a report reads the same way twice.
    """
    path = Path(path)
    if not path.exists():
        # the caller reports "no cases found" with the path it was given; a
        # traceback from inside the loader would say less and read worse
        return []
    files = sorted(path.glob("*.json")) if path.is_dir() else [path]
    cases = []
    for file in files:
        data = json.loads(file.read_text())
        cases.append(EvalCase.from_dict(data, name=file.stem))
    return cases


def verifier_said(verdict: GateVerdict, min_confidence: float) -> str:
    """Why the verifier turned a finding away, in the verifier's own terms.

    "low_confidence" covers three different events -- the verifier called
    the claim false, called it not worth fixing, or agreed with it but the
    two confidences multiplied below the bar. Only the last is a threshold
    question; the first two are the verifier disagreeing. Empty for drops
    that never reached the verifier.
    """
    if verdict.dropped_at is not DropStage.LOW_CONFIDENCE or verdict.verifier_confidence is None:
        return ""
    if verdict.reason == SKEPTIC_CALL_FAILED:
        return "verifier call failed"
    if not verdict.verifier_real:
        return "verifier: not real"
    if not verdict.verifier_actionable:
        return "verifier: real, not worth fixing"
    return (
        f"reviewer {verdict.finding.confidence:.2f} x verifier {verdict.verifier_confidence:.2f}"
        f" = {verdict.combined_confidence:.2f}, needs {min_confidence:.2f}"
    )


def _recorded_finding_items(response: dict | list | None) -> list[dict]:
    if isinstance(response, dict):
        items = response.get("findings", [])
        return items if isinstance(items, list) else []
    if isinstance(response, list):
        collected: list[dict] = []
        for entry in response:
            if isinstance(entry, dict):
                resp = entry.get("response")
                if isinstance(resp, dict) and isinstance(resp.get("findings"), list):
                    collected.extend(resp["findings"])
        return collected
    return []


def _hydrate_recorded_fields(candidates: list[Finding], response: dict | list | None) -> list[Finding]:
    """Preserve optional `explanation` and `suggested_fix` from recorded responses
    when the reviewer parser does not populate them directly.
    """
    items = _recorded_finding_items(response)
    if not items:
        return candidates
    by_key: dict[tuple[str, int, str, str], dict] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            key = (str(item["file"]), int(item["line"]), str(item["title"]), str(item["quoted_code"]))
        except (KeyError, TypeError, ValueError):
            continue
        by_key[key] = item
    if not by_key:
        return candidates

    hydrated: list[Finding] = []
    for f in candidates:
        raw = by_key.get((f.file, f.line, f.title, f.quoted_code))
        if raw is not None:
            expl = f.explanation or (str(raw["explanation"]) if raw.get("explanation") else "")
            fix = (
                f.suggested_fix
                if f.suggested_fix is not None
                else (str(raw["suggested_fix"]) if raw.get("suggested_fix") is not None else None)
            )
            if expl != f.explanation or fix != f.suggested_fix:
                f = replace(f, explanation=expl, suggested_fix=fix)
        hydrated.append(f)
    return hydrated


def run_case(
    case: EvalCase, review_llm=None, verify_llm=None, min_confidence: float = 0.7, proofs: bool = True
) -> CaseResult:
    """Run one case through the real context engine, reviewer and gate.

    The case's sources are written to a temporary directory because the
    context engine searches a working tree for callers — replaying against
    the real assembly step is the point, so faking it away would leave the
    part most likely to regress untested.
    """
    review_llm = review_llm or RecordedLlm(case.recorded_review)
    verify_llm = verify_llm or RecordedLlm(case.recorded_skeptic)

    diffmap = parse_diff(case.diff)
    result = CaseResult(name=case.name)

    with tempfile.TemporaryDirectory() as workdir:
        root = Path(workdir)
        for rel_path, text in case.head_sources.items():
            file = root / rel_path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)

        ctx = build_context(
            repo_root=root,
            diffmap=diffmap,
            head_sources=case.head_sources,
            base_sources=case.base_sources,
        )

        tally = CallTally()
        candidates = propose_findings_for_diffmap(diffmap, ctx.blocks, review_llm, tally=tally)
        if isinstance(review_llm, RecordedLlm):
            candidates = _hydrate_recorded_fields(candidates, review_llm._response)
        if proofs:
            candidates = (
                prove_signature_breaks(
                    root, ctx.signature_changes, diffmap, case.head_sources, case.base_sources
                )
                + candidates
            )
        result.review_calls = tally.made
        result.review_failures = tally.failed
        evidence = [case.diff] + [block.text for block in ctx.blocks]

        spans = {
            path: [(hunk.new_start, hunk.new_end) for hunk in file_diff.hunks]
            for path, file_diff in diffmap.items()
        }
        report = run_gate(
            candidates,
            evidence,
            lambda finding: case.head_sources.get(finding.file, ""),
            verify_llm,
            min_confidence=min_confidence,
            line_is_changed=lambda f: line_in_changed_hunk(f.line, spans.get(f.file, ())),
            file_sources=case.head_sources,
            hunk_spans_by_file=spans,
            base_file_sources=case.base_sources,
        )

    posted = [verdict.finding for verdict in report.posted]
    result.posted_findings = list(posted)
    dropped = list(report.dropped)
    matched_posted: set[int] = set()
    matched_dropped: set[int] = set()

    def first(items, taken, test):
        return next((i for i, item in enumerate(items) if i not in taken and test(item)), None)

    for expected in case.expected_findings:
        hit = first(posted, matched_posted, expected.matches)
        if hit is not None:
            matched_posted.add(hit)
            result.caught.append(expected)
            if posted[hit].proof:
                result.proven.append(expected)
            continue

        gone = first(dropped, matched_dropped, lambda v: expected.matches(v.finding))
        if gone is not None:
            matched_dropped.add(gone)
            verdict = dropped[gone]
            stage = verdict.dropped_at.value if verdict.dropped_at else "ranked out"
            result.gated.append((expected, stage, verifier_said(verdict, min_confidence)))
            continue

        result.missed.append(expected)

        near = first(posted, matched_posted, expected.located_at)
        if near is not None:
            matched_posted.add(near)
            result.near_misses.append((expected, posted[near].title, "posted"))
            continue
        near = first(dropped, matched_dropped, lambda v: expected.located_at(v.finding))
        if near is not None:
            matched_dropped.add(near)
            verdict = dropped[near]
            stage = verdict.dropped_at.value if verdict.dropped_at else "ranked out"
            result.near_misses.append((expected, verdict.finding.title, f"dropped: {stage}"))

    # Gate assertions: proposed, then correctly rejected. A leak here means
    # something the gate used to stop is now reaching pull requests.
    for expected in case.expect_gated:
        leaked = first(posted, matched_posted, expected.matches)
        if leaked is not None:
            matched_posted.add(leaked)
            result.gate_leaked.append(expected)
            continue

        gone = first(dropped, matched_dropped, lambda v: expected.matches(v.finding))
        if gone is None:
            result.gate_unexercised.append(expected)
            continue

        matched_dropped.add(gone)
        verdict = dropped[gone]
        actual = verdict.dropped_at.value if verdict.dropped_at else "ranked out"
        if expected.stage and actual != expected.stage:
            result.gate_wrong_stage.append((expected, actual))
        else:
            result.gate_held.append(expected)

    result.other_drops = [
        (
            v.finding,
            v.dropped_at.value if v.dropped_at else "ranked out",
            v.reason,
            verifier_said(v, min_confidence),
        )
        for i, v in enumerate(dropped) if i not in matched_dropped
    ]

    result.false_positives = [
        finding for i, finding in enumerate(posted) if i not in matched_posted
    ]
    return result


def run_suite(cases: list[EvalCase], **kwargs) -> EvalReport:
    return EvalReport(cases=[run_case(case, **kwargs) for case in cases])


def render_report(report: EvalReport) -> str:
    lines = [
        f"{len(report.cases)} case(s), {report.expected_total} expected finding(s)",
        "",
    ]
    for case in report.cases:
        lines.append(f"  {case.name}")
        for expected in case.caught:
            note = "  (proven by parsing, not proposed by the model)" if expected in case.proven else ""
            lines.append(f"    caught   {expected.file}:{expected.line}{note}")
        for expected, stage, said in case.gated:
            lines.append(f"    gated    {expected.file}:{expected.line}  ({stage})")
            if said:
                lines.append(f"               {said}")
        for expected in case.missed:
            lines.append(f"    missed   {expected.file}:{expected.line}")
        for expected in case.gate_held:
            lines.append(f"    gate ok  {expected.file}:{expected.line}  (rejected, as required)")
        for expected in case.gate_leaked:
            lines.append(f"    LEAKED   {expected.file}:{expected.line}  (gate should have rejected this)")
        for expected, actual in case.gate_wrong_stage:
            lines.append(
                f"    WRONG    {expected.file}:{expected.line}  "
                f"(rejected by {actual}, expected {expected.stage})"
            )
        for expected in case.gate_unexercised:
            lines.append(
                f"    untested {expected.file}:{expected.line}  (never proposed, so the gate never saw it)"
            )
        for expected, title, where in case.near_misses:
            lines.append(
                f"    near     {expected.file}:{expected.line}  right place, wording matched no "
                f"keyword ({where}): {title}"
            )
        for finding in case.false_positives:
            lines.append(f"    false +  {finding.file}:{finding.line}  {finding.title}")
        for finding, stage, reason, said in case.other_drops:
            lines.append(f"    dropped  {finding.file}:{finding.line}  [{stage}] {finding.title}")
            if said:
                lines.append(f"               {said}")
            if reason:
                lines.append(f"               {reason}")
        lines.append("")

    if report.near_miss_total:
        lines.append(
            f"{report.near_miss_total} near miss(es): a finding landed in the right place but its "
            "wording matched no keyword. Graded as missed -- read the titles above before "
            "trusting the catch rate."
        )
        lines.append("")
    if report.review_failures_total:
        lines.append(
            f"WARNING: {report.review_failures_total} of {report.review_calls_total} review call(s) "
            "failed. Those cases count as missed below, but the model never answered -- "
            "check the provider keys before reading the catch rate."
        )
        lines.append("")
    lines.append(
        f"catch rate {report.catch_rate:.0%}  "
        f"({report.caught_total} caught, {report.gated_total} gated, {report.missed_total} missed)"
    )
    if report.proven_total:
        lines.append(
            f"{report.proven_total} of the {report.caught_total} caught were proven by parsing "
            "and say nothing about the model (--no-proofs measures it alone)"
        )
    lines.append(
        f"false positives {report.false_positive_total} "
        f"({report.false_positive_rate:.2f} per expected finding)"
    )
    if (report.gate_held_total or report.gate_leaked_total
            or report.gate_unexercised_total or report.gate_wrong_stage_total):
        lines.append(
            f"gate assertions {report.gate_held_total} held, {report.gate_leaked_total} leaked, "
            f"{report.gate_wrong_stage_total} wrong stage, {report.gate_unexercised_total} untested"
        )
    return "\n".join(lines)


def report_to_dict(report: EvalReport) -> dict:
    return {
        "cases": [
            {
                "name": case.name,
                "caught": [f"{e.file}:{e.line}" for e in case.caught],
                "proven": [f"{e.file}:{e.line}" for e in case.proven],
                "gated": [
                    {"finding": f"{e.file}:{e.line}", "stage": stage, "verifier": said}
                    for e, stage, said in case.gated
                ],
                "missed": [f"{e.file}:{e.line}" for e in case.missed],
                "gate_held": [f"{e.file}:{e.line}" for e in case.gate_held],
                "gate_leaked": [f"{e.file}:{e.line}" for e in case.gate_leaked],
                "gate_unexercised": [f"{e.file}:{e.line}" for e in case.gate_unexercised],
                "near_misses": [
                    {"finding": f"{e.file}:{e.line}", "title": t, "where": w}
                    for e, t, w in case.near_misses
                ],
                "other_drops": [
                    {"file": f.file, "line": f.line, "title": f.title, "stage": st, "reason": r,
                     "verifier": said}
                    for f, st, r, said in case.other_drops
                ],
                "gate_wrong_stage": [
                    {"finding": f"{e.file}:{e.line}", "expected": e.stage, "actual": a}
                    for e, a in case.gate_wrong_stage
                ],
                "false_positives": [
                    {"file": f.file, "line": f.line, "title": f.title} for f in case.false_positives
                ],
            }
            for case in report.cases
        ],
        "expected_total": report.expected_total,
        "caught_total": report.caught_total,
        "gated_total": report.gated_total,
        "proven_total": report.proven_total,
        "missed_total": report.missed_total,
        "false_positive_total": report.false_positive_total,
        "catch_rate": round(report.catch_rate, 4),
        "false_positive_rate": round(report.false_positive_rate, 4),
        "gate_held_total": report.gate_held_total,
        "gate_leaked_total": report.gate_leaked_total,
        "gate_unexercised_total": report.gate_unexercised_total,
        "gate_wrong_stage_total": report.gate_wrong_stage_total,
        "near_miss_total": report.near_miss_total,
        "review_calls_total": report.review_calls_total,
        "review_failures_total": report.review_failures_total,
    }

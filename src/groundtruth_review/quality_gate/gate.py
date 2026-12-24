"""The quality gate: nothing reaches a pull request without clearing all of it.

Order matters and is deliberate:
  1. Hallucination check — free, no LLM call, kills the fabricated ones first
     so the (comparatively expensive) skeptic pass never wastes a call on a
     quote that doesn't even exist.
  2. Location check — also free: the quote is real, but is the line number
     attached to it inside a changed hunk? Runs before the fingerprint is
     used, because a bogus line produces a bogus fingerprint.
  3. Dedupe — a fingerprint lookup against everything already posted on this
     PR. Also free. No point cross-examining a finding that's already live.
  4. Skeptic cross-examination + confidence multiplication. A finding that
     carries a `proof` (the parser established it) skips this step: the
     checks above still apply to it, but there is no opinion left to ask.
  5. Rank and cap — survivors sorted by severity-weighted combined
     confidence, truncated to `max_findings`; nothing here rejects a
     finding, it just decides posting order and where the cutoff falls.

Every dropped finding is recorded with which stage killed it and why — that
record is what the eval harness grades against, and
it's what turns "the bot seems okay" into a measurable, improvable number.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace

from ..redact import MASK, mask_secrets
from .fingerprint import fingerprint as compute_fingerprint
from .hallucination import line_in_changed_hunk, locate_quote_in_file, quote_exists
from .models import DropStage, Finding, GateVerdict
from .skeptic import JsonLlm, SkepticVerdict, combined_confidence, cross_examine


def _evidence_texts_to_str(evidence_texts: list[str]) -> str:
    return "\n---\n".join(evidence_texts)


def _fingerprint_for(finding: Finding, hunk_text_for: Callable[[Finding], str]) -> str:
    return compute_fingerprint(
        finding.file, hunk_text_for(finding), finding.category, finding.quoted_code
    )


def _bad_location_verdict(finding: Finding, fp: str) -> GateVerdict:
    return GateVerdict(
        finding=finding,
        posted=False,
        fingerprint=fp,
        dropped_at=DropStage.BAD_LOCATION,
        reason=(
            f"{finding.file}:{finding.line} is not inside a changed hunk — the quote is "
            "real but its reported location is not, so a comment there could not be placed"
        ),
    )


def _run_skeptic_batch(
    to_verify: list[tuple[int, Finding, str, str]],
    llm: JsonLlm,
    max_workers: int,
) -> list[SkepticVerdict]:
    if max_workers > 1 and len(to_verify) > 1:
        with ThreadPoolExecutor(max_workers=min(max_workers, len(to_verify))) as pool:
            return list(pool.map(lambda item: cross_examine(item[1], item[3], llm), to_verify))
    return [cross_examine(finding, evidence, llm) for _, finding, _, evidence in to_verify]


def _mask_sources(sources: dict[str, str] | None) -> dict[str, str] | None:
    return None if sources is None else {path: mask_secrets(text) for path, text in sources.items()}


def _mask_finding(finding: Finding) -> Finding:
    fix = finding.suggested_fix
    return replace(
        finding,
        title=mask_secrets(finding.title),
        quoted_code=mask_secrets(finding.quoted_code),
        explanation=mask_secrets(finding.explanation),
        proof=mask_secrets(finding.proof),
        # A one-click suggestion holding the placeholder would commit it.
        suggested_fix=None if fix is not None and MASK in mask_secrets(fix) else fix,
    )


@dataclass
class GateReport:
    posted: list[GateVerdict] = field(default_factory=list)
    dropped: list[GateVerdict] = field(default_factory=list)

    @property
    def all(self) -> list[GateVerdict]:
        return self.posted + self.dropped


def run_gate(
    findings: list[Finding],
    evidence_texts: list[str],
    hunk_text_for: Callable[[Finding], str],
    llm: JsonLlm,
    seen_fingerprints: set[str] | None = None,
    min_confidence: float = 0.7,
    max_findings: int = 10,
    line_is_changed: Callable[[Finding], bool] | None = None,
    file_sources: dict[str, str] | None = None,
    hunk_spans_by_file: dict[str, list[tuple[int, int]]] | None = None,
    evidence_for_finding: Callable[[Finding], list[str]] | None = None,
    max_workers: int = 1,
    base_file_sources: dict[str, str] | None = None,
) -> GateReport:
    """Run every candidate finding through the full gate.

    `evidence_texts` is everything the reviewer was shown (diff + assembled
    context) — what the hallucination check searches. `hunk_text_for` maps a
    Finding to the text its fingerprint hashes — deliberately a callable
    rather than a `{file: text}` dict, and deliberately called **per
    finding**, not once per file: a fingerprint built from every added line
    in the whole file drifts whenever *anything* in that file changes, not
    just the code the finding is actually about, which produces duplicate
    comments and false "resolved" replies on findings nobody touched. The
    caller (`cli.py`) is the one that knows how to scope that text to a
    window around the finding's own line; this module only needs "give me
    the text for this finding," not how that text gets built.
    `seen_fingerprints` is the caller's memory of what's already posted on
    this PR (a set today; a database lookup in a real deployment) — findings
    are checked against a running copy that grows as this call proceeds, so
    two near-duplicate findings in the same batch also collapse correctly.
    `line_is_changed` answers "is this finding's line inside a changed hunk
    of its file?" — a callable for the same reason as `hunk_text_for`, so
    this module needs no diff parsing of its own. Left unset the check is
    skipped, which is what a caller holding findings with no diff behind
    them (a library user verifying claims against arbitrary evidence) wants.
    When `file_sources` and `hunk_spans_by_file` are provided, quotes for
    files present in `file_sources` are grounded directly against the file's
    source and off-by-few line numbers are snapped inside changed hunks before
    fingerprinting and cross-examination. `evidence_for_finding`, if provided,
    scopes the evidence passed to the skeptic per finding. `max_workers > 1`
    runs skeptic cross-examinations concurrently while keeping dedupe and
    ordering deterministic.
    """
    # The model saw masked code, so its quotes are masked too. Compare like with
    # like, and never repeat a secret in a comment.
    findings = [_mask_finding(f) for f in findings]
    evidence_texts = [mask_secrets(text) for text in evidence_texts]
    file_sources = _mask_sources(file_sources)
    base_file_sources = _mask_sources(base_file_sources)

    seen = set(seen_fingerprints or set())
    report = GateReport()
    posted_indexed: list[tuple[int, GateVerdict]] = []
    to_verify: list[tuple[int, Finding, str, str]] = []
    default_evidence: str | None = None

    for idx, finding in enumerate(findings):
        if not quote_exists(finding.quoted_code, evidence_texts):
            fp = _fingerprint_for(finding, hunk_text_for)
            report.dropped.append(
                GateVerdict(
                    finding=finding,
                    posted=False,
                    fingerprint=fp,
                    dropped_at=DropStage.HALLUCINATION,
                    reason="quoted_code was not found in the diff or assembled context",
                )
            )
            continue

        if (
            file_sources is not None
            and hunk_spans_by_file is not None
            and finding.file in file_sources
        ):
            file_spans = hunk_spans_by_file.get(finding.file, ())
            matched_line = locate_quote_in_file(
                finding.quoted_code,
                file_sources[finding.file],
                finding.line,
                file_spans,
            )
            if matched_line is None:
                if (
                    line_in_changed_hunk(finding.line, file_spans)
                    and base_file_sources is not None
                    and finding.file in base_file_sources
                    and quote_exists(finding.quoted_code, [base_file_sources[finding.file]])
                ):
                    matched_line = finding.line
                else:
                    fp = _fingerprint_for(finding, hunk_text_for)
                    if not line_in_changed_hunk(finding.line, file_spans):
                        report.dropped.append(_bad_location_verdict(finding, fp))
                    else:
                        report.dropped.append(
                            GateVerdict(
                                finding=finding,
                                posted=False,
                                fingerprint=fp,
                                dropped_at=DropStage.HALLUCINATION,
                                reason=f"quoted_code does not match {finding.file} near line {finding.line}",
                            )
                        )
                    continue
            if matched_line != finding.line:
                finding = replace(finding, line=matched_line)

        if line_is_changed is not None and not line_is_changed(finding):
            fp = _fingerprint_for(finding, hunk_text_for)
            report.dropped.append(_bad_location_verdict(finding, fp))
            continue

        fp = _fingerprint_for(finding, hunk_text_for)

        if fp in seen:
            report.dropped.append(
                GateVerdict(
                    finding=finding,
                    posted=False,
                    fingerprint=fp,
                    dropped_at=DropStage.DEDUPE,
                    reason="already posted on this PR (same file, same code, same category)",
                )
            )
            continue

        if finding.proof:
            # Established by parsing, not proposed by a model. It still had to
            # pass every free check above -- the quote is real, the line is
            # changed, it isn't a repeat -- but a skeptic's opinion cannot
            # improve on a fact, and asking would put a paid call, and a way
            # to be talked out of something true, in front of it.
            seen.add(fp)
            posted_indexed.append(
                (
                    idx,
                    GateVerdict(
                        finding=finding,
                        posted=True,
                        fingerprint=fp,
                        combined_confidence=max(0.0, min(1.0, finding.confidence)),
                    ),
                )
            )
            continue

        if evidence_for_finding is not None:
            evidence = _evidence_texts_to_str(evidence_for_finding(finding))
        else:
            if default_evidence is None:
                default_evidence = _evidence_texts_to_str(evidence_texts)
            evidence = default_evidence
        to_verify.append((idx, finding, fp, evidence))

    verdicts = _run_skeptic_batch(to_verify, llm, max_workers)

    for (idx, finding, fp, _evidence), verdict in zip(to_verify, verdicts, strict=True):
        if fp in seen:
            report.dropped.append(
                GateVerdict(
                    finding=finding,
                    posted=False,
                    fingerprint=fp,
                    dropped_at=DropStage.DEDUPE,
                    reason="already posted on this PR (same file, same code, same category)",
                )
            )
            continue

        combined = combined_confidence(finding.confidence, verdict)
        said = {
            "verifier_confidence": verdict.confidence,
            "verifier_real": verdict.is_real,
            "verifier_actionable": verdict.is_actionable,
        }

        if combined < min_confidence:
            report.dropped.append(
                GateVerdict(
                    finding=finding,
                    posted=False,
                    fingerprint=fp,
                    combined_confidence=combined,
                    dropped_at=DropStage.LOW_CONFIDENCE,
                    reason=verdict.reason or f"combined confidence {combined:.2f} below {min_confidence}",
                    **said,
                )
            )
            continue

        seen.add(fp)
        posted_indexed.append(
            (
                idx,
                GateVerdict(
                    finding=finding,
                    posted=True,
                    fingerprint=fp,
                    combined_confidence=combined,
                    **said,
                ),
            )
        )

    posted_indexed.sort(key=lambda item: item[0])
    report.posted = [verdict for _, verdict in posted_indexed]
    report.posted.sort(key=lambda v: v.score, reverse=True)
    overflow = report.posted[max_findings:]
    report.posted = report.posted[:max_findings]
    for verdict in overflow:
        report.dropped.append(
            GateVerdict(
                finding=verdict.finding,
                posted=False,
                fingerprint=verdict.fingerprint,
                combined_confidence=verdict.combined_confidence,
                reason=f"ranked below the top {max_findings} findings for this review",
                verifier_confidence=verdict.verifier_confidence,
                verifier_real=verdict.verifier_real,
                verifier_actionable=verdict.verifier_actionable,
            )
        )

    return report

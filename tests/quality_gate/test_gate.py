import threading
import time

from groundtruth_review.quality_gate.fingerprint import fingerprint as compute_fingerprint
from groundtruth_review.quality_gate.gate import run_gate
from groundtruth_review.quality_gate.models import DropStage, Finding, Severity

EVIDENCE = [
    "def calculate_discount(self, price, promos):\n"
    "    rate = sum(p.rate for p in promos)\n"
    "    return price * rate"
]


def _hunk_text_for(_finding_obj) -> str:
    return EVIDENCE[0]


class FakeLlm:
    def __init__(self, response=None):
        self._response = response or {"is_real": True, "is_actionable": True, "confidence": 0.95}

    def complete_json(self, system, user):
        return self._response


def _finding(quoted_code="rate = sum(p.rate for p in promos)", confidence=0.9, category="correctness"):
    return Finding(
        file="invoice.py",
        line=2,
        category=category,
        severity=Severity.HIGH,
        confidence=confidence,
        title="Discount can exceed 100%",
        quoted_code=quoted_code,
    )


_HUNK_SPANS = [(1, 3)]


def _line_is_changed(finding_obj) -> bool:
    return any(start <= finding_obj.line <= end for start, end in _HUNK_SPANS)


def test_a_real_verified_finding_gets_posted():
    report = run_gate([_finding()], EVIDENCE, _hunk_text_for, FakeLlm())
    assert len(report.posted) == 1
    assert report.dropped == []


def test_hallucinated_quote_is_dropped_before_any_skeptic_call():
    llm = FakeLlm()
    finding = _finding(quoted_code="this text does not appear anywhere in the evidence")
    report = run_gate([finding], EVIDENCE, _hunk_text_for, llm)
    assert report.posted == []
    assert report.dropped[0].dropped_at == DropStage.HALLUCINATION


def test_already_seen_fingerprint_is_deduped():
    finding = _finding()
    from groundtruth_review.quality_gate.fingerprint import fingerprint as fp

    already_posted = {fp("invoice.py", _hunk_text_for(finding), "correctness", finding.quoted_code)}
    report = run_gate([finding], EVIDENCE, _hunk_text_for, FakeLlm(), seen_fingerprints=already_posted)
    assert report.posted == []
    assert report.dropped[0].dropped_at == DropStage.DEDUPE


def test_skeptic_rejection_drops_the_finding():
    llm = FakeLlm({"is_real": False, "is_actionable": False, "confidence": 0.9})
    report = run_gate([_finding()], EVIDENCE, _hunk_text_for, llm)
    assert report.posted == []
    assert report.dropped[0].dropped_at == DropStage.LOW_CONFIDENCE


def test_low_combined_confidence_is_dropped():
    # reviewer 0.9 x skeptic 0.5 = 0.45, below the 0.7 default bar
    llm = FakeLlm({"is_real": True, "is_actionable": True, "confidence": 0.5})
    report = run_gate([_finding(confidence=0.9)], EVIDENCE, _hunk_text_for, llm)
    assert report.posted == []
    assert report.dropped[0].dropped_at == DropStage.LOW_CONFIDENCE


def test_overflow_beyond_max_findings_is_dropped_not_posted():
    findings = [
        _finding(quoted_code="rate = sum(p.rate for p in promos)", category=f"cat{i}")
        for i in range(3)
    ]
    # each needs its own fingerprint (different category) so dedupe doesn't eat them first
    report = run_gate(findings, EVIDENCE, _hunk_text_for, FakeLlm(), max_findings=2)
    assert len(report.posted) == 2
    assert len(report.dropped) == 1


def test_two_distinct_findings_in_the_same_hunk_both_survive():
    evidence = ["def process(a, b):\n    x = a / b\n    y = risky_call(a)\n    return x, y"]
    findings = [
        Finding("proc.py", 2, "correctness", Severity.HIGH, 0.9, "Division by zero", "x = a / b"),
        Finding("proc.py", 3, "security", Severity.HIGH, 0.9, "Unvalidated call", "y = risky_call(a)"),
    ]
    report = run_gate(findings, evidence, lambda f: evidence[0], FakeLlm())
    assert len(report.posted) == 2


def test_dropped_finding_records_a_human_readable_reason():
    finding = _finding(quoted_code="this text does not appear anywhere")
    report = run_gate([finding], EVIDENCE, _hunk_text_for, FakeLlm())
    assert report.dropped[0].reason  # non-empty, not just a stage enum


def test_hunk_text_for_is_called_per_finding_not_once_for_all():
    # This is the actual DD-031-class regression: two findings in the same
    # file must be able to get DIFFERENT hunk text (and therefore stay
    # independently identified) instead of sharing one file-wide value.
    calls = []

    def hunk_text_for(finding):
        calls.append(finding.line)
        return f"hunk-for-line-{finding.line}"

    findings = [
        Finding("a.py", 5, "correctness", Severity.HIGH, 0.9, "Finding A", "code near line 5"),
        Finding("a.py", 50, "security", Severity.HIGH, 0.9, "Finding B", "code near line 50"),
    ]
    evidence = ["code near line 5", "code near line 50"]
    run_gate(findings, evidence, hunk_text_for, FakeLlm())
    assert calls == [5, 50]  # called once per finding, with that finding's own line


def test_a_real_quote_with_a_line_outside_the_diff_is_dropped():
    # the quote is genuine, the line number is not — this used to survive the
    # gate and then fail silently when the platform refused to place a
    # comment on a line that is not part of the diff
    finding = _finding()
    misplaced = Finding(**{**finding.__dict__, "line": 87})
    report = run_gate(
        [misplaced], EVIDENCE, _hunk_text_for, FakeLlm(), line_is_changed=_line_is_changed
    )
    assert report.posted == []
    assert report.dropped[0].dropped_at == DropStage.BAD_LOCATION
    assert "invoice.py:87" in report.dropped[0].reason


def test_a_line_inside_the_hunk_still_posts():
    report = run_gate(
        [_finding()], EVIDENCE, _hunk_text_for, FakeLlm(), line_is_changed=_line_is_changed
    )
    assert len(report.posted) == 1


def test_no_location_check_configured_means_no_location_drops():
    # a library user verifying claims against arbitrary evidence has no diff
    # to check a line against; the gate must not invent a failure for them
    misplaced = Finding(**{**_finding().__dict__, "line": 87})
    report = run_gate([misplaced], EVIDENCE, _hunk_text_for, FakeLlm())
    assert len(report.posted) == 1


def test_file_grounding_snaps_off_by_one_line_and_updates_fingerprint():
    file_source = (
        "def calculate_discount(self, price, promos):\n"  # 1
        "    rate = sum(p.rate for p in promos)\n"  # 2
        "    return price * rate\n"  # 3
    )
    # Model reports line 3, but quote is actually on line 2 inside hunk (1, 3).
    finding = Finding(
        file="invoice.py",
        line=3,
        category="correctness",
        severity=Severity.HIGH,
        confidence=0.9,
        title="Discount can exceed 100%",
        quoted_code="rate = sum(p.rate for p in promos)",
        explanation="Rates can sum above 1.0.",
        suggested_fix="rate = min(1.0, sum(p.rate for p in promos))",
    )
    hunk_calls: list[int] = []

    def scoped_hunk_text(f: Finding) -> str:
        hunk_calls.append(f.line)
        return f"window-around-{f.line}"

    report = run_gate(
        [finding],
        EVIDENCE,
        scoped_hunk_text,
        FakeLlm(),
        file_sources={"invoice.py": file_source},
        hunk_spans_by_file={"invoice.py": [(1, 3)]},
    )
    assert len(report.posted) == 1
    verdict = report.posted[0]
    assert verdict.finding.line == 2
    assert verdict.finding.explanation == "Rates can sum above 1.0."
    assert verdict.finding.suggested_fix == "rate = min(1.0, sum(p.rate for p in promos))"
    # hunk_text_for must have been called with the snapped line (2), not 3
    assert hunk_calls == [2]
    expected_fp = compute_fingerprint(
        "invoice.py", "window-around-2", "correctness", finding.quoted_code
    )
    assert verdict.fingerprint == expected_fp


def test_file_grounding_drops_cross_file_quote_inside_hunk_as_hallucination():
    # Quote exists in global PR evidence (from other.py), and reported line 2
    # is inside invoice.py's changed hunk — but the quote is NOT in invoice.py.
    invoice_source = "def invoice_total(a, b):\n    return a + b\n"
    other_evidence = "def other_fn(x, y):\n    secret_token = load_raw_secret(x, y)\n"
    finding = Finding(
        file="invoice.py",
        line=2,
        category="security",
        severity=Severity.HIGH,
        confidence=0.95,
        title="Raw secret logged",
        quoted_code="secret_token = load_raw_secret(x, y)",
    )
    report = run_gate(
        [finding],
        [invoice_source, other_evidence],
        lambda f: invoice_source,
        FakeLlm(),
        file_sources={"invoice.py": invoice_source},
        hunk_spans_by_file={"invoice.py": [(1, 2)]},
    )
    assert report.posted == []
    assert len(report.dropped) == 1
    assert report.dropped[0].dropped_at == DropStage.HALLUCINATION
    assert report.dropped[0].reason == "quoted_code does not match invoice.py near line 2"


def test_file_grounding_drops_outside_hunk_when_not_snappable_as_bad_location():
    invoice_source = (
        "def helper():\n"  # 1
        "    return 1\n"  # 2
        "def invoice_total(a, b):\n"  # 3
        "    return a + b\n"  # 4
    )
    finding = Finding(
        file="invoice.py",
        line=1,
        category="correctness",
        severity=Severity.LOW,
        confidence=0.9,
        title="Unused helper",
        quoted_code="def helper():\n    return 1",
    )
    report = run_gate(
        [finding],
        [invoice_source],
        lambda f: invoice_source,
        FakeLlm(),
        file_sources={"invoice.py": invoice_source},
        hunk_spans_by_file={"invoice.py": [(3, 4)]},
    )
    assert report.posted == []
    assert report.dropped[0].dropped_at == DropStage.BAD_LOCATION


def test_file_not_in_file_sources_falls_back_to_line_is_changed():
    finding = Finding(
        file="untouched.py",
        line=2,
        category="correctness",
        severity=Severity.HIGH,
        confidence=0.9,
        title="Issue in untouched file",
        quoted_code="rate = sum(p.rate for p in promos)",
    )
    report = run_gate(
        [finding],
        EVIDENCE,
        _hunk_text_for,
        FakeLlm(),
        line_is_changed=lambda f: f.file == "invoice.py",
        file_sources={"invoice.py": EVIDENCE[0]},
        hunk_spans_by_file={"invoice.py": [(1, 3)]},
    )
    assert report.posted == []
    assert report.dropped[0].dropped_at == DropStage.BAD_LOCATION


def test_evidence_for_finding_scopes_skeptic_evidence():
    seen_prompts: list[str] = []

    class CapturingLlm:
        def complete_json(self, system: str, user: str) -> dict:
            seen_prompts.append(user)
            return {"is_real": True, "is_actionable": True, "confidence": 0.95}

    global_evidence = [EVIDENCE[0], "UNRELATED_PR_FILE_SECRET_NOISE"]
    report = run_gate(
        [_finding()],
        global_evidence,
        _hunk_text_for,
        CapturingLlm(),
        evidence_for_finding=lambda f: [f"SCOPED_FOR_{f.file}:{f.line}"],
    )
    assert len(report.posted) == 1
    assert len(seen_prompts) == 1
    assert "SCOPED_FOR_invoice.py:2" in seen_prompts[0]
    assert "UNRELATED_PR_FILE_SECRET_NOISE" not in seen_prompts[0]


def test_concurrent_skeptic_preserves_deterministic_results_and_dedupe():
    # Two twin findings (same file, hunk, category, quote) plus two distinct
    # findings. Force the second twin to finish faster than the first to prove
    # deterministic input-order dedupe.
    evidence = [
        "def process(a, b):\n"
        "    x = a / b\n"
        "    y = risky_call(a)\n"
        "    z = other_call(b)\n"
        "    return x, y, z"
    ]
    findings = [
        Finding("proc.py", 2, "correctness", Severity.HIGH, 0.95, "Div by zero A", "x = a / b"),
        Finding("proc.py", 2, "correctness", Severity.HIGH, 0.85, "Div by zero B", "x = a / b"),
        Finding("proc.py", 3, "security", Severity.HIGH, 0.9, "Risky call", "y = risky_call(a)"),
        Finding("proc.py", 4, "conventions", Severity.LOW, 0.9, "Other call", "z = other_call(b)"),
    ]

    lock = threading.Lock()
    active = 0
    max_active = 0

    class ConcurrentFakeLlm:
        def complete_json(self, system: str, user: str) -> dict:
            nonlocal active, max_active
            with lock:
                active += 1
                max_active = max(max_active, active)
            try:
                # Delay the first twin slightly so the second twin finishes earlier.
                if "Div by zero A" in user:
                    time.sleep(0.05)
                else:
                    time.sleep(0.01)
                return {"is_real": True, "is_actionable": True, "confidence": 0.9}
            finally:
                with lock:
                    active -= 1

    seq_report = run_gate(findings, evidence, lambda f: evidence[0], ConcurrentFakeLlm(), max_workers=1)
    conc_report = run_gate(findings, evidence, lambda f: evidence[0], ConcurrentFakeLlm(), max_workers=4)

    assert max_active >= 2
    assert [v.finding.title for v in conc_report.posted] == [v.finding.title for v in seq_report.posted]
    assert [v.fingerprint for v in conc_report.posted] == [v.fingerprint for v in seq_report.posted]
    # First twin "Div by zero A" must win deterministically; "Div by zero B" is deduped.
    assert "Div by zero A" in [v.finding.title for v in conc_report.posted]
    assert len(conc_report.dropped) == 1
    assert conc_report.dropped[0].finding.title == "Div by zero B"
    assert conc_report.dropped[0].dropped_at == DropStage.DEDUPE

"""Tests for SARIF 2.1.0 static-analyzer ingestion."""

import difflib
import json
from pathlib import Path

import pytest

from groundtruth_review.context_engine import parse_diff
from groundtruth_review.quality_gate import Severity, line_in_changed_hunk, run_gate
from groundtruth_review.sarif import load_sarif_findings


def _diff(path: str, base: str, head: str) -> str:
    body = "".join(
        difflib.unified_diff(
            base.splitlines(keepends=True),
            head.splitlines(keepends=True),
            f"a/{path}",
            f"b/{path}",
        )
    )
    return f"diff --git a/{path} b/{path}\n{body}"


class _NeverAsked:
    def complete_json(self, system, user):
        raise AssertionError("SARIF proven findings must not be sent to the skeptic")


def _write_sarif(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_loads_ruff_semgrep_and_tsc_sarif_with_path_normalization_and_mapping(tmp_path):
    py_base = "def ok():\n    return 1\n"
    py_head = (
        "import sqlite3\n\n"
        "def run_query(user_input):\n"
        "    conn = sqlite3.connect(':memory:')\n"
        "    return conn.execute(f'SELECT * FROM t WHERE id={user_input}')\n"
    )
    ts_base = "export const val = 1;\n"
    ts_head = "export function greet(name: string): string {\n    return name.trim();\n}\n"

    diff_text = _diff("src/db.py", py_base, py_head) + _diff("web/greet.ts", ts_base, ts_head)
    diffmap = parse_diff(diff_text)
    head_sources = {"src/db.py": py_head, "web/greet.ts": ts_head}

    semgrep_sarif = _write_sarif(
        tmp_path / "semgrep.sarif",
        {
            "version": "2.1.0",
            "runs": [
                {
                    "tool": {
                        "driver": {
                            "name": "Semgrep",
                            "rules": [
                                {
                                    "id": "python.lang.security.audit.formatted-sql-query",
                                    "properties": {"tags": ["security", "CWE-89"]},
                                }
                            ],
                        }
                    },
                    "results": [
                        {
                            "ruleId": "python.lang.security.audit.formatted-sql-query",
                            "level": "error",
                            "message": {"text": "Detected possible formatted SQL query."},
                            "locations": [
                                {
                                    "physicalLocation": {
                                        "artifactLocation": {
                                            "uri": f"file://{tmp_path.as_posix()}/src/db.py"
                                        },
                                        "region": {"startLine": 5},
                                    }
                                }
                            ],
                        }
                    ],
                }
            ],
        },
    )

    ruff_sarif = _write_sarif(
        tmp_path / "ruff.sarif",
        {
            "version": "2.1.0",
            "runs": [
                {
                    "tool": {"driver": {"name": "ruff"}},
                    "results": [
                        {
                            "ruleId": "E711",
                            "level": "warning",
                            "message": {"text": "Comparison to None should be 'is None'."},
                            "locations": [
                                {
                                    "physicalLocation": {
                                        "artifactLocation": {"uri": "./src\\db.py"},
                                        "region": {"startLine": 4},
                                    }
                                }
                            ],
                        }
                    ],
                }
            ],
        },
    )

    tsc_sarif = _write_sarif(
        tmp_path / "tsc.sarif",
        {
            "version": "2.1.0",
            "runs": [
                {
                    "tool": {
                        "driver": {
                            "name": "tsc",
                            "rules": [
                                {"id": "TS2322", "defaultConfiguration": {"level": "note"}},
                                {"id": "TS0000"},
                            ],
                        }
                    },
                    "artifacts": [{"location": {"uri": "web/greet.ts"}}],
                    "results": [
                        {
                            "rule": {"id": "TS2322"},
                            "message": {"text": "Type mismatch note."},
                            "locations": [
                                {
                                    "physicalLocation": {
                                        "artifactLocation": {"index": 0},
                                        "region": {"startLine": 2},
                                    }
                                }
                            ],
                        },
                        {
                            "ruleId": "TS0000",
                            "message": {"text": "Informational message without level."},
                            "locations": [
                                {
                                    "physicalLocation": {
                                        "artifactLocation": {"uri": "web/greet.ts"},
                                        "region": {"startLine": 1},
                                    }
                                }
                            ],
                        },
                    ],
                }
            ],
        },
    )

    findings = load_sarif_findings(
        [semgrep_sarif, ruff_sarif, tsc_sarif], diffmap, head_sources, repo_root=tmp_path
    )
    assert len(findings) == 4

    sqli, ruff_f, tsc_note, tsc_info = findings
    assert sqli.file == "src/db.py"
    assert sqli.line == 5
    assert sqli.severity is Severity.HIGH
    assert sqli.category == "security"
    assert sqli.confidence == pytest.approx(0.95)
    assert sqli.quoted_code == "return conn.execute(f'SELECT * FROM t WHERE id={user_input}')"
    assert sqli.proof == (
        "Reported by static analyzer: Semgrep (python.lang.security.audit.formatted-sql-query)"
    )
    assert sqli.explanation == "Detected possible formatted SQL query."

    assert ruff_f.severity is Severity.MEDIUM
    assert ruff_f.category == "correctness"
    assert ruff_f.proof == "Reported by static analyzer: ruff (E711)"

    assert tsc_note.severity is Severity.LOW
    assert tsc_note.file == "web/greet.ts"
    assert tsc_note.line == 2
    assert tsc_note.proof == "Reported by static analyzer: tsc (TS2322)"

    assert tsc_info.severity is Severity.INFO


def _loc(uri: str, line: int) -> list[dict]:
    return [{"physicalLocation": {"artifactLocation": {"uri": uri}, "region": {"startLine": line}}}]


def test_filters_outside_diff_hunks_short_quotes_and_unmodified_files(tmp_path):
    base = "\n".join(f"line_{i} = {i}" for i in range(1, 21)) + "\n"
    head_lines = base.splitlines()
    head_lines[18] = "line_19 = 999  # changed"
    head_lines.append("x = 1")  # too short (< 8 chars)
    head = "\n".join(head_lines) + "\n"

    diffmap = parse_diff(_diff("app.py", base, head))
    sarif = _write_sarif(
        tmp_path / "out.sarif",
        {
            "version": "2.1.0",
            "runs": [
                {
                    "tool": {"driver": {"name": "ruff"}},
                    "results": [
                        # Outside diff hunk (line 2)
                        {
                            "ruleId": "R1",
                            "level": "error",
                            "message": {"text": "Outside hunk"},
                            "locations": _loc("app.py", 2),
                        },
                        # File not in diffmap
                        {
                            "ruleId": "R2",
                            "level": "error",
                            "message": {"text": "Other file"},
                            "locations": _loc("other.py", 1),
                        },
                        # Line in hunk, but quote too short ("x = 1" is 5 chars)
                        {
                            "ruleId": "R3",
                            "level": "error",
                            "message": {"text": "Too short"},
                            "locations": _loc("app.py", 21),
                        },
                        # Valid finding inside hunk
                        {
                            "ruleId": "R4",
                            "level": "warning",
                            "message": {"text": "Valid finding inside hunk"},
                            "locations": _loc("app.py", 19),
                        },
                    ],
                }
            ],
        },
    )

    findings = load_sarif_findings([sarif], diffmap, {"app.py": head}, repo_root=tmp_path)
    assert len(findings) == 1
    assert findings[0].line == 19
    assert findings[0].quoted_code == "line_19 = 999  # changed"


def test_sarif_findings_pass_quality_gate_without_skeptic(tmp_path):
    base = "def f():\n    return 1\n"
    head = "def f():\n    eval('1 + 1')\n"
    diff_text = _diff("m.py", base, head)
    diffmap = parse_diff(diff_text)
    sarif = _write_sarif(
        tmp_path / "bandit.sarif",
        {
            "version": "2.1.0",
            "runs": [
                {
                    "tool": {"driver": {"name": "Bandit"}},
                    "results": [
                        {
                            "ruleId": "B307",
                            "level": "error",
                            "message": {"text": "Use of eval() is insecure (CWE-95)."},
                            "locations": _loc("m.py", 2),
                        }
                    ],
                }
            ],
        },
    )
    findings = load_sarif_findings([sarif], diffmap, {"m.py": head})
    spans = {p: [(h.new_start, h.new_end) for h in fd.hunks] for p, fd in diffmap.items()}
    report = run_gate(
        findings,
        [diff_text],
        lambda f: head,
        _NeverAsked(),
        line_is_changed=lambda f: line_in_changed_hunk(f.line, spans.get(f.file, ())),
    )
    assert len(report.posted) == 1
    assert report.posted[0].combined_confidence == pytest.approx(0.95)
    assert report.posted[0].finding.category == "security"


def test_malformed_sarif_files_and_bad_entries_are_tolerated(tmp_path, caplog):
    base = "def ok():\n    return 1\n"
    head = "def ok():\n    return 1 + 2\n"
    diffmap = parse_diff(_diff("m.py", base, head))

    missing = tmp_path / "missing.sarif"
    bad_json = tmp_path / "bad.sarif"
    bad_json.write_text("{not valid json", encoding="utf-8")
    wrong_shape = _write_sarif(tmp_path / "wrong.sarif", ["not", "an", "object"])
    mixed = _write_sarif(
        tmp_path / "mixed.sarif",
        {
            "version": "2.1.0",
            "runs": [
                "not-a-dict",
                {
                    "tool": {"driver": {"name": "ruff"}},
                    "results": [
                        "bad-result",
                        {"ruleId": "PASS", "kind": "pass", "locations": []},
                        {
                            "ruleId": "SUPP",
                            "suppressions": [{"kind": "inSource"}],
                            "locations": _loc("m.py", 2),
                        },
                        {"ruleId": "NO_LOC", "locations": [{"physicalLocation": {}}]},
                        {
                            "ruleId": "BAD_LINE",
                            "locations": [
                                {
                                    "physicalLocation": {
                                        "artifactLocation": {"uri": "m.py"},
                                        "region": {"startLine": True},
                                    }
                                }
                            ],
                        },
                        {
                            "ruleId": "OK1",
                            "level": "warning",
                            "message": {"text": "Kept entry"},
                            "locations": _loc("m.py", 2),
                        },
                    ],
                },
            ],
        },
    )

    findings = load_sarif_findings([missing, bad_json, wrong_shape, mixed], diffmap, {"m.py": head})
    assert len(findings) == 1
    assert findings[0].title == "[ruff/OK1] Kept entry"
    assert any(
        "sarif_load_failed" in rec.message or "sarif_malformed" in rec.message
        for rec in caplog.records
    )

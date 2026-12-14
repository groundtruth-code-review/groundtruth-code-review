"""Load SARIF 2.1.0 static-analyzer reports into proven `Finding` objects.

Static analyzers (ruff, semgrep, tsc, gosec, bandit, eslint, etc.) emit
SARIF 2.1.0 JSON. Because a static analyzer report is a deterministic tool
result rather than an LLM claim, findings scoped to the PR's changed hunks
carry a `proof` string so the quality gate bypasses the skeptic pass while
still enforcing quote grounding, diff-hunk location, and dedupe.
"""

from __future__ import annotations

import json
import logging
import posixpath
import re
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import unquote, urlparse

from .context_engine import DiffMap
from .quality_gate import Finding, Severity, line_in_changed_hunk

logger = logging.getLogger(__name__)

_MIN_QUOTE_LENGTH = 8
_SARIF_CONFIDENCE = 0.95
_LEVEL_MAP = {
    "error": Severity.HIGH,
    "warning": Severity.MEDIUM,
    "note": Severity.LOW,
    "none": Severity.INFO,
}
_SECURITY_RE = re.compile(
    r"(?:\bsecurity\b|\bcwe\b|cwe-\d+|injection|\bxss\b|\bsqli\b|\bcsrf\b|\bssrf\b|"
    r"traversal|vulnerability|\bowasp\b|\bsecret\b|credential|hardcoded)",
    re.IGNORECASE,
)


def _normalize_uri(uri: str, repo_root: Path | None) -> str:
    """Normalize a SARIF artifact URI into a repo-relative POSIX path."""
    raw = uri.strip()
    if not raw:
        return ""
    if raw.startswith("file://"):
        parsed = urlparse(raw)
        path_part = unquote(parsed.path)
        if re.match(r"^/[A-Za-z]:/", path_part):
            path_part = path_part[1:]
        raw = path_part
    else:
        raw = unquote(raw)

    norm = raw.replace("\\", "/")

    if repo_root is not None:
        root_candidates = {
            repo_root.as_posix().replace("\\", "/").rstrip("/"),
            repo_root.resolve().as_posix().replace("\\", "/").rstrip("/"),
        }
        for root_prefix in sorted(root_candidates, key=len, reverse=True):
            if root_prefix and norm.startswith(root_prefix + "/"):
                norm = norm[len(root_prefix) + 1 :]
                break

    while norm.startswith("./"):
        norm = norm[2:]
    norm = norm.lstrip("/")
    if not norm:
        return ""
    cleaned = posixpath.normpath(norm)
    return "" if cleaned in (".", "..") or cleaned.startswith("../") else cleaned


def _build_rule_index(run: dict) -> dict[str, dict]:
    rules: dict[str, dict] = {}
    tool = run.get("tool")
    if not isinstance(tool, dict):
        return rules
    components: list[dict] = []
    driver = tool.get("driver")
    if isinstance(driver, dict):
        components.append(driver)
    extensions = tool.get("extensions")
    if isinstance(extensions, list):
        components.extend(ext for ext in extensions if isinstance(ext, dict))

    for comp in components:
        comp_rules = comp.get("rules")
        if not isinstance(comp_rules, list):
            continue
        for rule in comp_rules:
            if not isinstance(rule, dict):
                continue
            rule_id = rule.get("id")
            if isinstance(rule_id, str) and rule_id:
                rules[rule_id] = rule
    return rules


def _extract_location(result: dict, artifacts: object) -> tuple[str, int] | None:
    locations = result.get("locations")
    if not isinstance(locations, list):
        return None

    for loc in locations:
        if not isinstance(loc, dict):
            continue
        phys = loc.get("physicalLocation")
        if not isinstance(phys, dict):
            continue
        artifact = phys.get("artifactLocation")
        if not isinstance(artifact, dict):
            continue
        uri = artifact.get("uri")
        if not isinstance(uri, str) or not uri.strip():
            idx = artifact.get("index")
            if isinstance(idx, int) and not isinstance(idx, bool) and isinstance(artifacts, list):
                if 0 <= idx < len(artifacts) and isinstance(artifacts[idx], dict):
                    art_loc = artifacts[idx].get("location")
                    if isinstance(art_loc, dict) and isinstance(art_loc.get("uri"), str):
                        uri = art_loc["uri"]
        if not isinstance(uri, str) or not uri.strip():
            continue

        region = phys.get("region")
        if not isinstance(region, dict):
            continue
        line = region.get("startLine")
        if not isinstance(line, int) or isinstance(line, bool) or line < 1:
            continue
        return uri, line
    return None


def _extract_message(result: dict, rule: dict | None) -> str:
    msg = result.get("message")
    if isinstance(msg, dict):
        text = msg.get("text") or msg.get("markdown")
        if isinstance(text, str) and text.strip():
            return text.strip()
    elif isinstance(msg, str) and msg.strip():
        return msg.strip()

    if rule is not None:
        short = rule.get("shortDescription")
        if isinstance(short, dict) and isinstance(short.get("text"), str) and short["text"].strip():
            return short["text"].strip()
        name = rule.get("name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    return ""


def _resolve_severity(result: dict, rule: dict | None) -> Severity:
    level = result.get("level")
    if not isinstance(level, str) and rule is not None:
        default_cfg = rule.get("defaultConfiguration")
        if isinstance(default_cfg, dict):
            level = default_cfg.get("level")
    if isinstance(level, str):
        return _LEVEL_MAP.get(level.strip().lower(), Severity.INFO)
    return Severity.INFO


def _resolve_category(rule_id: str, result: dict, rule: dict | None, message: str) -> str:
    candidates: list[str] = [rule_id, message]
    for container in (result, rule):
        if not isinstance(container, dict):
            continue
        props = container.get("properties")
        if isinstance(props, dict):
            if "security-severity" in props:
                return "security"
            tags = props.get("tags")
            if isinstance(tags, list):
                candidates.extend(str(t) for t in tags if t is not None)
            cat = props.get("category")
            if isinstance(cat, str):
                candidates.append(cat)
    if rule is not None:
        for key in ("name",):
            if isinstance(rule.get(key), str):
                candidates.append(rule[key])
        short = rule.get("shortDescription")
        if isinstance(short, dict) and isinstance(short.get("text"), str):
            candidates.append(short["text"])

    if any(_SECURITY_RE.search(text) for text in candidates if text):
        return "security"
    return "correctness"


def _tool_name(run: dict) -> str:
    tool = run.get("tool")
    if isinstance(tool, dict):
        driver = tool.get("driver")
        if isinstance(driver, dict):
            name = driver.get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()
    return "unknown"


def _rule_id(result: dict) -> str:
    rid = result.get("ruleId")
    if isinstance(rid, str) and rid.strip():
        return rid.strip()
    rule_ref = result.get("rule")
    if isinstance(rule_ref, dict):
        rid = rule_ref.get("id")
        if isinstance(rid, str) and rid.strip():
            return rid.strip()
    return "unknown"


def load_sarif_findings(
    sarif_paths: Iterable[Path | str],
    diffmap: DiffMap,
    head_sources: dict[str, str],
    repo_root: Path | str | None = None,
) -> list[Finding]:
    """Parse SARIF 2.1.0 files and return proven `Finding` objects inside `diffmap`.

    Malformed files or invalid result entries are logged and skipped rather
    than raising.
    """
    root_path = Path(repo_root) if repo_root is not None else None
    spans_by_file = {
        path: [(hunk.new_start, hunk.new_end) for hunk in file_diff.hunks]
        for path, file_diff in diffmap.items()
    }
    lines_cache: dict[str, list[str]] = {}
    findings: list[Finding] = []

    for raw_path in sarif_paths:
        sarif_path = Path(raw_path)
        try:
            payload = json.loads(sarif_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning("sarif_load_failed path=%s error=%s", sarif_path, exc)
            continue

        if not isinstance(payload, dict) or not isinstance(payload.get("runs"), list):
            logger.warning("sarif_malformed path=%s reason=missing_runs_list", sarif_path)
            continue

        for run in payload["runs"]:
            if not isinstance(run, dict):
                continue
            results = run.get("results")
            if not isinstance(results, list):
                continue

            tool_name = _tool_name(run)
            rule_index = _build_rule_index(run)
            artifacts = run.get("artifacts")

            for result in results:
                if not isinstance(result, dict):
                    continue
                if result.get("kind") in ("pass", "notApplicable"):
                    continue
                suppressions = result.get("suppressions")
                if isinstance(suppressions, list) and suppressions:
                    continue

                loc = _extract_location(result, artifacts)
                if loc is None:
                    continue
                raw_uri, line = loc
                rel_path = _normalize_uri(raw_uri, root_path)
                if not rel_path or rel_path not in diffmap:
                    continue
                if not line_in_changed_hunk(line, spans_by_file.get(rel_path, ())):
                    continue

                source = head_sources.get(rel_path)
                if not source:
                    continue
                file_lines = lines_cache.setdefault(rel_path, source.splitlines())
                if not (1 <= line <= len(file_lines)):
                    continue
                quoted = file_lines[line - 1].strip()
                if len(quoted) < _MIN_QUOTE_LENGTH:
                    continue

                rule_id = _rule_id(result)
                rule = rule_index.get(rule_id)
                message = _extract_message(result, rule) or f"{tool_name} reported {rule_id}"
                first_line = " ".join(message.splitlines()[0].split())
                title_body = first_line if len(first_line) <= 140 else first_line[:139] + "…"
                prefix = f"[{tool_name}/{rule_id}]" if rule_id != "unknown" else f"[{tool_name}]"

                findings.append(
                    Finding(
                        file=rel_path,
                        line=line,
                        category=_resolve_category(rule_id, result, rule, message),
                        severity=_resolve_severity(result, rule),
                        confidence=_SARIF_CONFIDENCE,
                        title=f"{prefix} {title_body}",
                        quoted_code=quoted,
                        proof=f"Reported by static analyzer: {tool_name} ({rule_id})",
                        explanation=message,
                    )
                )

    return findings

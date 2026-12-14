"""Parse a unified diff into a per-file map of hunks and added lines.

This is the one thing every other piece of the review depends on: which files
changed, which lines were added (1-indexed, matching the new/head version of
the file), and where each hunk sits. Nothing here is language-aware — it's
plain text parsing of the unified diff format git/GitHub/GitLab/Bitbucket all
produce.
"""

from __future__ import annotations

import fnmatch
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import PurePosixPath

_FILE_HEADER_RE = re.compile(r"^\+\+\+ (?:b/)?(?P<path>.+)$")
_OLD_FILE_HEADER_RE = re.compile(r"^--- (?:a/)?(?P<path>.+)$")
_HUNK_HEADER_RE = re.compile(
    r"^@@ -(?P<old_start>\d+)(?:,(?P<old_count>\d+))? "
    r"\+(?P<new_start>\d+)(?:,(?P<new_count>\d+))? @@"
)

DEFAULT_EXCLUDE_PATTERNS: tuple[str, ...] = (
    # Lockfiles
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "Pipfile.lock",
    "Cargo.lock",
    "go.sum",
    "composer.lock",
    "Gemfile.lock",
    # Minified / bundled
    "*.min.js",
    "*.min.css",
    "*.map",
    # Generated code
    "*.pb.go",
    "*_pb2.py",
    "*.generated.*",
    "*.g.dart",
    # Snapshots
    "*.snap",
    # Vendored / build directories
    "vendor/**",
    "node_modules/**",
    "dist/**",
    "build/**",
    "**/vendor/**",
    "**/node_modules/**",
    "**/dist/**",
    "**/build/**",
)


@dataclass(frozen=True)
class Hunk:
    """One contiguous block of change within a file."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    added_lines: tuple[int, ...]  # 1-indexed line numbers in the new file
    removed_count: int
    header: str = ""  # the raw "@@ -a,b +c,d @@ ..." line
    lines: tuple[str, ...] = ()  # raw body lines, each still carrying its +/-/space prefix
    deleted_lines: tuple[int, ...] = ()  # 1-indexed line numbers in the old file

    @property
    def new_end(self) -> int:
        return self.new_start + max(self.new_count - 1, 0)


@dataclass
class FileDiff:
    path: str
    is_new: bool = False
    is_deleted: bool = False
    hunks: list[Hunk] = field(default_factory=list)
    added: set[int] = field(default_factory=set)  # union of every hunk's added_lines
    deleted: set[int] = field(default_factory=set)  # union of every hunk's deleted_lines


# file path -> its diff
DiffMap = dict[str, FileDiff]


def parse_diff(diff_text: str) -> DiffMap:
    """Parse a unified diff (as produced by `git diff`, a GitHub/GitLab/
    Bitbucket API diff endpoint, or `git format-patch`) into a DiffMap.

    Deliberately forgiving: unparseable or binary-looking sections are
    skipped rather than raising, because a partially-broken diff should
    degrade the review, not crash it.
    """
    diffmap: DiffMap = {}
    current: FileDiff | None = None
    old_path: str | None = None
    added_in_hunk: list[int] = []
    deleted_in_hunk: list[int] = []
    removed_in_hunk = 0
    body_lines: list[str] = []
    pending_hunk_header: dict | None = None

    def flush_hunk() -> None:
        nonlocal added_in_hunk, deleted_in_hunk, removed_in_hunk, body_lines, pending_hunk_header
        if current is not None and pending_hunk_header is not None:
            current.hunks.append(
                Hunk(
                    old_start=pending_hunk_header["old_start"],
                    old_count=pending_hunk_header["old_count"],
                    new_start=pending_hunk_header["new_start"],
                    new_count=pending_hunk_header["new_count"],
                    added_lines=tuple(added_in_hunk),
                    removed_count=removed_in_hunk,
                    header=pending_hunk_header["raw"],
                    lines=tuple(body_lines),
                    deleted_lines=tuple(deleted_in_hunk),
                )
            )
            current.added.update(added_in_hunk)
            current.deleted.update(deleted_in_hunk)
        added_in_hunk = []
        deleted_in_hunk = []
        removed_in_hunk = 0
        body_lines = []
        pending_hunk_header = None

    old_line = 0
    new_line = 0

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("diff --git "):
            flush_hunk()
            current = None
            old_path = None
            continue

        om = _OLD_FILE_HEADER_RE.match(raw_line)
        if om:
            old_path = om.group("path")
            continue

        m = _FILE_HEADER_RE.match(raw_line)
        if m:
            flush_hunk()
            path = m.group("path")
            if path == "/dev/null":
                if old_path and old_path != "/dev/null":
                    current = diffmap.setdefault(old_path, FileDiff(path=old_path, is_deleted=True))
                    current.is_deleted = True
                else:
                    current = None
                old_path = None
                continue
            is_new = old_path == "/dev/null"
            current = diffmap.setdefault(path, FileDiff(path=path, is_new=is_new))
            if is_new:
                current.is_new = True
            old_path = None
            continue

        if current is None:
            continue

        hm = _HUNK_HEADER_RE.match(raw_line)
        if hm:
            flush_hunk()
            old_start = int(hm.group("old_start"))
            new_start = int(hm.group("new_start"))
            old_count = int(hm.group("old_count") or "1")
            new_count = int(hm.group("new_count") or "1")
            pending_hunk_header = {
                "old_start": old_start,
                "old_count": old_count,
                "new_start": new_start,
                "new_count": new_count,
                "raw": raw_line,
            }
            old_line = old_start
            new_line = new_start
            continue

        if pending_hunk_header is None:
            continue

        if raw_line.startswith("+") and not raw_line.startswith("+++"):
            added_in_hunk.append(new_line)
            new_line += 1
            body_lines.append(raw_line)
        elif raw_line.startswith("-") and not raw_line.startswith("---"):
            deleted_in_hunk.append(old_line)
            removed_in_hunk += 1
            old_line += 1
            body_lines.append(raw_line)
        elif raw_line.startswith("\\"):
            # "\ No newline at end of file" — not a content line.
            continue
        else:
            # Context line (starts with a space, or empty).
            old_line += 1
            new_line += 1
            body_lines.append(raw_line)

    flush_hunk()
    return diffmap


def render_file_diff(path: str, file_diff: FileDiff, hunks: list[Hunk] | None = None) -> str:
    """Reconstruct a standalone, readable diff snippet for just this one
    file — what a per-file review batch actually gets shown (see
    `reviewer.propose_findings_for_diffmap`), and still substring-matchable
    by `quality_gate`'s hallucination check, since it's built from the exact
    same raw lines the original diff had.

    `hunks` renders a subset of the file's hunks instead of all of them, for
    a file whose whole diff would not fit one review call's budget.
    """
    old_hdr = "--- /dev/null" if file_diff.is_new else f"--- a/{path}"
    new_hdr = "+++ /dev/null" if file_diff.is_deleted else f"+++ b/{path}"
    lines = [old_hdr, new_hdr]
    for hunk in file_diff.hunks if hunks is None else hunks:
        lines.append(hunk.header)
        lines.extend(hunk.lines)
    return "\n".join(lines)


def _segment_to_regex(segment: str) -> str:
    out: list[str] = []
    i = 0
    n = len(segment)
    while i < n:
        ch = segment[i]
        if ch == "*":
            out.append("[^/]*")
            i += 1
        elif ch == "?":
            out.append("[^/]")
            i += 1
        elif ch == "[":
            j = i + 1
            if j < n and segment[j] in ("!", "^"):
                j += 1
            if j < n and segment[j] == "]":
                j += 1
            while j < n and segment[j] != "]":
                j += 1
            if j >= n:
                out.append(re.escape(ch))
                i += 1
            else:
                body = segment[i + 1 : j]
                if body.startswith("!"):
                    body = "^" + body[1:]
                out.append(f"[{body}]")
                i = j + 1
        else:
            out.append(re.escape(ch))
            i += 1
    return "".join(out)


@lru_cache(maxsize=256)
def _compile_path_glob(pattern: str) -> re.Pattern[str]:
    pat = pattern.replace("\\", "/").lstrip("/")
    if pat.startswith("./"):
        pat = pat[2:]
    if pat.endswith("/"):
        pat = pat + "**"
    parts = pat.split("/")
    regex_parts: list[str] = ["^"]
    for idx, part in enumerate(parts):
        is_last = idx == len(parts) - 1
        if part == "**":
            if is_last:
                regex_parts.append(".*")
            else:
                regex_parts.append("(?:[^/]+/)*")
        else:
            regex_parts.append(_segment_to_regex(part))
            if not is_last:
                regex_parts.append("/")
    regex_parts.append("$")
    return re.compile("".join(regex_parts))


def _matches_pattern(path: str, pattern: str) -> bool:
    norm = path.replace("\\", "/").lstrip("/")
    if norm.startswith("./"):
        norm = norm[2:]
    pat = pattern.replace("\\", "/")
    if "/" not in pat:
        return fnmatch.fnmatchcase(PurePosixPath(norm).name, pat)
    return bool(_compile_path_glob(pat).match(norm))


def filter_diffmap(
    diffmap: DiffMap,
    exclude_patterns: Iterable[str] | None = None,
    *,
    include_defaults: bool = True,
) -> tuple[DiffMap, list[str]]:
    """Filter out noisy/generated/vendored paths from a `DiffMap`.

    Returns `(kept_diffmap, skipped_paths)` preserving iteration order.
    """
    patterns: list[str] = []
    if include_defaults:
        patterns.extend(DEFAULT_EXCLUDE_PATTERNS)
    if exclude_patterns is not None:
        patterns.extend(exclude_patterns)

    if not patterns:
        return dict(diffmap), []

    kept: DiffMap = {}
    skipped: list[str] = []
    for path, file_diff in diffmap.items():
        if any(_matches_pattern(path, pat) for pat in patterns):
            skipped.append(path)
        else:
            kept[path] = file_diff
    return kept, skipped

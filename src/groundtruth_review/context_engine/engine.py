"""Assemble the actual context payload sent to the reviewer.

This is the recipe: for every changed line, find the whole function it lives
in (never review a line in isolation); for every changed function, find who
calls it and whether its signature changed since the base commit (a changed
signature promotes its callers from "nice to have" to "must include" — a
caller still passing the old argument list is exactly the bug a diff-only
review cannot see); for the code a change adds, find the definitions of the
functions it starts calling; follow callers one or two more steps out; then
pack everything into a fixed token budget, dropping the least important
pieces first and always saying what was dropped.

Every step here is a rule, not a decision the model makes: the same diff
builds the same context, and the cost of sending it is known beforehand.

No LLM call happens here. This module's whole job is deciding what an LLM
*should* see, not talking to one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .callers import find_callers, find_definitions
from .chunker import CodeChunk, enclosing_chunks, find_by_name, parse_ast, parse_file, parse_type_chunks
from .diffmap import DiffMap

_CHARS_PER_TOKEN = 3.5  # same rough heuristic the original design used


def _estimate_tokens(text: str) -> int:
    return max(1, int(len(text) / _CHARS_PER_TOKEN))


@dataclass
class ContextBlock:
    label: str
    text: str
    # 0 = the changed function itself, 1 = a direct caller, 2 = a function the
    # changed code calls, 3+ = a caller further out (one more tier per hop).
    # Higher tiers are degraded and dropped first when the budget runs short.
    tier: int
    must_include: bool = False
    source_files: frozenset[str] = field(default_factory=frozenset)

    @property
    def tokens(self) -> int:
        return _estimate_tokens(self.text)


def blocks_for_file(blocks: list[ContextBlock], path: str) -> list[ContextBlock]:
    """Return blocks relevant to `path` (or untagged global blocks), preserving order."""
    return [b for b in blocks if not b.source_files or path in b.source_files]


@dataclass(frozen=True)
class SignatureChange:
    """A function whose header differs between the base and the head, with
    where it sits in the head file. Recorded here, where the comparison is
    already made, so nothing downstream has to redo it.
    """

    path: str
    name: str
    start_line: int
    end_line: int


@dataclass
class ReviewContext:
    blocks: list[ContextBlock] = field(default_factory=list)
    estimated_tokens: int = 0
    cut: list[str] = field(default_factory=list)  # labels dropped/degraded, for transparency
    signature_changes: list[SignatureChange] = field(default_factory=list)


def _normalized_header(header: str) -> str:
    return " ".join(header.split())


def _signature(chunk) -> str:
    """What a function's signature is, for deciding whether it changed.

    The header is only the first line, and for a signature wrapped one
    parameter per line (what Black produces for anything long) the first
    line is `def f(` before and after a parameter is added -- so comparing
    headers called that unchanged. This reads through the line where the
    parameter list closes. A signature that fits on one line comes out
    exactly as the header did, return annotation included.
    """
    text = chunk.text
    open_at = text.find("(")
    if open_at != -1:
        depth = 0
        for i in range(open_at, len(text)):
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
                if depth == 0:
                    end = text.find("\n", i)
                    return _normalized_header(text if end == -1 else text[:end])
    return _normalized_header(chunk.header)  # no parameter list we can read: first line, as before


# Calls worth looking up: a bare `name(` that is not a method on something,
# plus `self.name(` / `cls.name(` / `this.name(`, which are calls into the same
# class. `obj.name(` is left out on purpose -- `.get(` on a dict and `.get(` on
# this repo's own class look identical to a text search.
_BARE_CALL = re.compile(r"(?<![\w.])([A-Za-z_]\w*)\s*\(")
_SELF_CALL = re.compile(r"\b(?:self|cls|this)\.([A-Za-z_]\w*)\s*\(")
_DEFINES = ("def", "function", "func", "fn")
_NOT_CALLEES = frozenset(
    """if elif else for while switch catch with return yield await assert raise try except finally
    and or not in is lambda class def function func fn new delete typeof sizeof
    print len range str int float bool list dict set tuple bytes type object super isinstance issubclass
    open sorted reversed min max sum any all map filter zip enumerate repr id iter next hash round abs
    getattr setattr hasattr callable format join append extend
    make cap panic recover close copy complex real imag clear require""".split()
)

_PASCAL_TYPE_RE = re.compile(r"\b([A-Z][A-Za-z0-9]*[a-z][A-Za-z0-9]*)\b")
_NOT_TYPES = frozenset(
    """Any Optional Union List Dict Set Tuple Sequence Mapping Iterable Callable Literal Final
    Protocol Self Never NoReturn TypeVar Generic ClassVar Annotated
    Exception BaseException ValueError TypeError KeyError RuntimeError OSError IOError
    AttributeError NotImplementedError AssertionError StopIteration IndexError LookupError
    ImportError NameError SyntaxError ZeroDivisionError OverflowError TimeoutError
    Path PurePath PurePosixPath
    Object String Number Boolean Symbol BigInt Array Promise Error Date RegExp Map Set
    WeakMap WeakSet Record Partial Required Readonly Pick Omit Exclude Extract NonNullable
    ReturnType Parameters InstanceType Awaited Uint8Array Int32Array
    Context Duration Error Mutex RWMutex WaitGroup Reader Writer Closer
    Option Result Vec Box Arc Rc String Str""".split()
)

_MAX_LOOKUPS_PER_CHUNK = 10  # names looked up per changed function, resolved or not
_MAX_DEFINITION_SEARCHES = 60  # repository searches for definitions, per review
_MAX_INDIRECT_SEARCHES = 25  # caller searches beyond the first hop, per review


def _node_text(node, source_bytes: bytes) -> str:
    if node is None:
        return ""
    return source_bytes[node.start_byte() : node.end_byte()].decode("utf-8", errors="ignore")


def _extract_callee_from_node(node, source_bytes: bytes, lang: str) -> str | None:
    kind = node.kind()
    if kind == "call":
        fn = node.child_by_field_name("function")
        if fn is not None:
            fn_kind = fn.kind()
            if fn_kind in ("identifier", "constant"):
                return _node_text(fn, source_bytes)
            if fn_kind == "attribute":
                obj = fn.child_by_field_name("object")
                attr = fn.child_by_field_name("attribute")
                if obj is not None and attr is not None and _node_text(obj, source_bytes) in ("self", "cls"):
                    return _node_text(attr, source_bytes)
            return None
        # Ruby `call` uses `receiver` and `method`
        method = node.child_by_field_name("method")
        if method is not None:
            recv = node.child_by_field_name("receiver")
            if recv is None or _node_text(recv, source_bytes) == "self":
                return _node_text(method, source_bytes)
        return None

    if kind == "call_expression":
        fn = node.child_by_field_name("function")
        if fn is None:
            return None
        while fn.kind() == "generic_function":
            fn = fn.child_by_field_name("function")
            if fn is None:
                return None
        fn_kind = fn.kind()
        if fn_kind == "identifier":
            return _node_text(fn, source_bytes)
        if fn_kind == "member_expression":
            obj = fn.child_by_field_name("object")
            prop = fn.child_by_field_name("property")
            if obj is not None and prop is not None and (
                obj.kind() == "this" or _node_text(obj, source_bytes) in ("this", "self")
            ):
                return _node_text(prop, source_bytes)
            return None
        if fn_kind == "selector_expression" and lang == "go":
            operand = fn.child_by_field_name("operand")
            field_node = fn.child_by_field_name("field")
            if operand is not None and field_node is not None and operand.kind() == "identifier":
                return _node_text(field_node, source_bytes)
            return None
        if fn_kind == "scoped_identifier":
            name_node = fn.child_by_field_name("name")
            if name_node is not None:
                return _node_text(name_node, source_bytes)
            return None
        if fn_kind == "field_expression":
            arg = fn.child_by_field_name("value") or fn.child_by_field_name("argument")
            field_node = fn.child_by_field_name("field")
            if (
                arg is not None
                and field_node is not None
                and _node_text(arg, source_bytes) in ("self", "this")
            ):
                return _node_text(field_node, source_bytes)
            return None
        return None

    if kind == "method_invocation":
        obj = node.child_by_field_name("object")
        name_node = node.child_by_field_name("name")
        if name_node is not None and (
            obj is None or obj.kind() == "this" or _node_text(obj, source_bytes) in ("this", "super")
        ):
            return _node_text(name_node, source_bytes)
        return None

    if kind == "method_call_expression":
        recv = node.child_by_field_name("receiver")
        name_node = node.child_by_field_name("name")
        if name_node is not None and recv is not None and _node_text(recv, source_bytes) == "self":
            return _node_text(name_node, source_bytes)
        return None

    if kind in ("new_expression", "object_creation_expression"):
        ctor = node.child_by_field_name("constructor") or node.child_by_field_name("type")
        if ctor is not None and ctor.kind() in ("identifier", "type_identifier"):
            return _node_text(ctor, source_bytes)
        return None

    return None


def _callee_names_ast(
    tree, lang: str, source: str, own_name: str, target_lines: set[int] | None
) -> list[str] | None:
    source_bytes = source.encode("utf-8")
    names: list[str] = []
    root = tree.root_node()

    def walk(node) -> None:
        start_line = node.start_position().row + 1
        end_line = node.end_position().row + 1
        if target_lines is not None and not any(start_line <= ln <= end_line for ln in target_lines):
            return

        extracted = _extract_callee_from_node(node, source_bytes, lang)
        if (
            extracted
            and extracted != own_name
            and extracted not in _NOT_CALLEES
            and len(extracted) >= 3
            and extracted not in names
        ):
            names.append(extracted)

        for i in range(node.child_count()):
            walk(node.child(i))

    walk(root)
    if not names and root.has_error():
        return None
    return names


def _callee_names(
    lines: list[str],
    own_name: str,
    *,
    source: str | None = None,
    path: str | None = None,
    target_lines: set[int] | None = None,
    parsed_ast=None,
) -> list[str]:
    """Names of functions called on these lines, in order of first appearance.

    Uses Tree-sitter AST call extraction when `source` and `path` (or `parsed_ast`)
    are available and a grammar parses cleanly; falls back to regex otherwise.
    """
    if source is not None and (parsed_ast is not None or path is not None):
        parsed = parsed_ast if parsed_ast is not None else parse_ast(source, path)
        if parsed is not None:
            tree, lang = parsed
            ast_names = _callee_names_ast(tree, lang, source, own_name, target_lines)
            if ast_names is not None:
                return ast_names

    names: list[str] = []
    for line in lines:
        if line.lstrip().startswith(("#", "//", "*", "/*")):
            continue
        for rx in (_BARE_CALL, _SELF_CALL):
            for match in rx.finditer(line):
                name = match.group(1)
                before = line[: match.start()].rstrip()
                if before.endswith(_DEFINES):  # `def name(` defines it; it doesn't call it
                    continue
                if name == own_name or name in _NOT_CALLEES or len(name) < 3 or name in names:
                    continue
                names.append(name)
    return names


def _referenced_type_names(
    source: str,
    path: str,
    chunk: CodeChunk,
    parsed_ast=None,
) -> list[str]:
    """Type/class/struct/interface names referenced inside `chunk`."""
    names: list[str] = []

    def add(name: str) -> None:
        if (
            name
            and name != chunk.name
            and len(name) >= 3
            and name not in _NOT_TYPES
            and name not in _NOT_CALLEES
            and name not in names
        ):
            names.append(name)

    parsed = parsed_ast if parsed_ast is not None else parse_ast(source, path)
    if parsed is not None:
        tree, lang = parsed
        source_bytes = source.encode("utf-8")
        root = tree.root_node()
        if not root.has_error():
            def collect_python_types(node) -> None:
                if node.kind() == "identifier":
                    add(_node_text(node, source_bytes))
                for i in range(node.child_count()):
                    collect_python_types(node.child(i))

            def walk(node) -> None:
                start_line = node.start_position().row + 1
                end_line = node.end_position().row + 1
                if end_line < chunk.start_line or start_line > chunk.end_line:
                    return
                kind = node.kind()
                if lang == "python":
                    if kind == "type":
                        collect_python_types(node)
                        return
                    if kind == "attribute":
                        obj = node.child_by_field_name("object")
                        if obj is not None and obj.kind() == "identifier":
                            text = _node_text(obj, source_bytes)
                            if _PASCAL_TYPE_RE.fullmatch(text):
                                add(text)
                else:
                    if kind == "type_identifier":
                        add(_node_text(node, source_bytes))
                    elif kind in ("new_expression", "object_creation_expression"):
                        ctor = node.child_by_field_name("constructor") or node.child_by_field_name("type")
                        if ctor is not None and ctor.kind() in ("identifier", "type_identifier"):
                            add(_node_text(ctor, source_bytes))
                for i in range(node.child_count()):
                    walk(node.child(i))

            walk(root)
            return names

    for line in chunk.text.splitlines():
        if line.lstrip().startswith(("#", "//", "*", "/*")):
            continue
        for m in _PASCAL_TYPE_RE.finditer(line):
            add(m.group(1))
    return names


class _Files:
    """Reads and parses each file at most once per review."""

    def __init__(self, root: Path):
        self.root = root
        self._sources: dict[str, str | None] = {}
        self._chunks: dict[str, list[CodeChunk] | None] = {}
        self._type_chunks: dict[str, list[CodeChunk] | None] = {}

    def _source(self, path: str) -> str | None:
        if path not in self._sources:
            try:
                self._sources[path] = (self.root / path).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                self._sources[path] = None
        return self._sources[path]

    def chunks(self, path: str) -> list[CodeChunk] | None:
        if path not in self._chunks:
            source = self._source(path)
            self._chunks[path] = None if source is None else parse_file(source, path)
        return self._chunks[path]

    def type_chunks(self, path: str) -> list[CodeChunk] | None:
        if path not in self._type_chunks:
            source = self._source(path)
            self._type_chunks[path] = None if source is None else parse_type_chunks(source, path)
        return self._type_chunks[path]

    def chunk_at(self, path: str, line: int, innermost: bool = False) -> CodeChunk | None:
        found = [c for c in (self.chunks(path) or []) if c.start_line <= line <= c.end_line]
        if not found:
            return None
        return min(found, key=lambda c: c.size) if innermost else found[0]

    def type_chunk_at(self, path: str, line: int) -> CodeChunk | None:
        found = [c for c in (self.type_chunks(path) or []) if c.start_line <= line <= c.end_line]
        if not found:
            return None
        return min(found, key=lambda c: c.size)


def _match_chunk_by_name(
    bchunk: CodeChunk, base_chunks: list[CodeChunk], head_chunks: list[CodeChunk]
) -> CodeChunk | None:
    """Find the surviving head chunk corresponding to `bchunk`, or None if removed."""
    if not head_chunks:
        return None
    head_matches = [c for c in head_chunks if c.name == bchunk.name]
    if not head_matches:
        return None
    base_matches = [c for c in base_chunks if c.name == bchunk.name]
    if len(head_matches) >= len(base_matches):
        try:
            idx = base_matches.index(bchunk)
        except ValueError:
            idx = 0
        return head_matches[min(idx, len(head_matches) - 1)]
    # Fewer occurrences in head than in base: match by identical text first,
    # else None if this one disappeared.
    for hm in head_matches:
        if hm.text == bchunk.text:
            return hm
    return None


def build_context(
    repo_root: Path | str,
    diffmap: DiffMap,
    head_sources: dict[str, str],
    base_sources: dict[str, str] | None = None,
    budget_tokens: int = 25_000,
    max_callers_per_symbol: int = 5,
    caller_depth: int = 2,
    include_callees: bool = True,
    max_indirect_callers: int = 2,
    max_callees_per_chunk: int = 4,
) -> ReviewContext:
    """Build the labeled, budgeted context payload for one review.

    `head_sources` / `base_sources` map repo-relative path -> full file text,
    for the new and old side of the diff respectively. `base_sources` is
    optional — without it, signature-change detection is simply skipped, not
    an error (the review still works, it just can't promote callers on a
    changed contract).

    `caller_depth` is how many steps out callers are followed: 1 is the
    functions that call a changed one, 2 adds who calls those. Callers past
    the first step are optional context and are the first thing the budget
    drops. `include_callees` adds the definitions of functions the changed
    lines start calling, so the reviewer can see what a new call actually
    does. Both are bounded (`max_indirect_callers`, `max_callees_per_chunk`,
    and a fixed cap on searches per review) so a large pull request cannot
    turn into a search of the whole repository.
    """
    root = Path(repo_root)
    base_sources = base_sources or {}
    files = _Files(root)

    candidates: list[ContextBlock] = []
    seen_labels: dict[str, ContextBlock] = {}
    signature_changed_names: set[str] = set()
    signature_changes: list[SignatureChange] = []

    # (path, start_line, end_line) of every chunk included as changed code. The
    # other kinds of block are held back and filtered against it, rather than
    # appended inline, because the chunk one of them duplicates may live in a
    # file this loop has not reached yet.
    Span = tuple[str, int, int]
    changed_blocks_by_span: dict[Span, ContextBlock] = {}
    caller_candidates: list[tuple[Span, ContextBlock]] = []
    callee_candidates: list[tuple[Span, ContextBlock]] = []
    # direct callers, as (path, chunk, the changed function they lead back to, origin files)
    frontier_by_span: dict[Span, tuple[str, CodeChunk, str, set[str]]] = {}
    # definition lookups are repository searches: remember each answer, and stop
    # searching once a review has spent its allowance
    definitions_seen: dict[str, list] = {}

    def record_caller(
        hit,
        target_name: str,
        origin_path: str,
        promoted: bool,
        *,
        deleted_target: bool = False,
    ) -> None:
        caller_chunk = files.chunk_at(hit.path, hit.line)
        if caller_chunk is None:
            return

        if deleted_target:
            reason = ", deleted"
        elif promoted:
            reason = ", signature changed"
        else:
            reason = ""
        clabel = (
            f"{hit.path}#L{caller_chunk.start_line}-{caller_chunk.end_line} "
            f"(caller of {target_name}{reason})"
        )
        cspan = (hit.path, caller_chunk.start_line, caller_chunk.end_line)
        if clabel in seen_labels:
            existing = seen_labels[clabel]
            existing.source_files = existing.source_files | frozenset({origin_path})
            if promoted:
                existing.must_include = True
        else:
            cblock = ContextBlock(
                label=clabel,
                text=caller_chunk.text,
                tier=1,
                must_include=promoted,
                source_files=frozenset({origin_path}),
            )
            seen_labels[clabel] = cblock
            caller_candidates.append((cspan, cblock))

        if cspan in frontier_by_span:
            frontier_by_span[cspan][3].add(origin_path)
        else:
            frontier_by_span[cspan] = (hit.path, caller_chunk, target_name, {origin_path})

    def lookup_definitions(symbol: str) -> list:
        if symbol not in definitions_seen:
            if len(definitions_seen) >= _MAX_DEFINITION_SEARCHES:
                return []
            try:
                definitions_seen[symbol] = find_definitions(root, symbol)
            except Exception:
                definitions_seen[symbol] = []  # a failed lookup costs a block, never the review
        return definitions_seen[symbol]

    for path, filediff in diffmap.items():
        if not filediff.added and not filediff.deleted:
            continue
        has_head = path in head_sources
        has_base = path in base_sources
        if not has_head and not (filediff.deleted and has_base):
            continue

        head_source = head_sources[path] if has_head else ""
        head_lines = head_source.splitlines() if has_head else []
        head_chunks = parse_file(head_source, path) if has_head else []
        head_type_chunks = parse_type_chunks(head_source, path) if has_head else []
        head_ast = parse_ast(head_source, path) if has_head else None

        base_source = base_sources.get(path, "")
        base_chunks = parse_file(base_source, path) if has_base else []
        base_type_chunks = parse_type_chunks(base_source, path) if (has_base and filediff.deleted) else []

        changed_chunks: list[CodeChunk] = []
        changed_chunk_keys: set[tuple[str, int, int]] = set()

        def add_changed_chunk(c: CodeChunk) -> None:
            key = (c.name, c.start_line, c.end_line)
            if key not in changed_chunk_keys:
                changed_chunk_keys.add(key)
                changed_chunks.append(c)

        if has_head and filediff.added:
            for c in enclosing_chunks(head_chunks, filediff.added):
                add_changed_chunk(c)
            uncovered_added = {
                ln
                for ln in filediff.added
                if not any(c.start_line <= ln <= c.end_line for c in changed_chunks)
            }
            if uncovered_added:
                for tc in enclosing_chunks(head_type_chunks, uncovered_added):
                    add_changed_chunk(tc)

        deleted_chunks: list[CodeChunk] = []
        deleted_chunk_keys: set[tuple[str, int, int]] = set()

        def add_deleted_chunk(c: CodeChunk) -> None:
            key = (c.name, c.start_line, c.end_line)
            if key not in deleted_chunk_keys:
                deleted_chunk_keys.add(key)
                deleted_chunks.append(c)

        if filediff.deleted:
            if has_base and (base_chunks or base_type_chunks):
                base_deleted_leaf = enclosing_chunks(base_chunks, filediff.deleted)
                for bchunk in base_deleted_leaf:
                    head_match = _match_chunk_by_name(bchunk, base_chunks, head_chunks) if has_head else None
                    if head_match is None:
                        add_deleted_chunk(bchunk)
                    else:
                        add_changed_chunk(head_match)

                uncovered_del = {
                    ln
                    for ln in filediff.deleted
                    if not any(c.start_line <= ln <= c.end_line for c in base_deleted_leaf)
                }
                if uncovered_del and base_type_chunks:
                    for btchunk in enclosing_chunks(base_type_chunks, uncovered_del):
                        head_tmatch = (
                            _match_chunk_by_name(btchunk, base_type_chunks, head_type_chunks)
                            if has_head
                            else None
                        )
                        if head_tmatch is None:
                            add_deleted_chunk(btchunk)
                        elif not any(
                            c.start_line <= head_tmatch.start_line <= c.end_line
                            for c in changed_chunks
                        ):
                            add_changed_chunk(head_tmatch)
            elif has_head:
                del_head_lines: set[int] = set()
                for hunk in filediff.hunks:
                    if hunk.removed_count > 0 and not hunk.added_lines:
                        if hunk.new_start >= 1:
                            del_head_lines.add(hunk.new_start)
                        if hunk.lines:
                            nl = hunk.new_start
                            for raw in hunk.lines:
                                if raw.startswith("+") and not raw.startswith("+++"):
                                    nl += 1
                                elif raw.startswith("-") and not raw.startswith("---"):
                                    if nl >= 1:
                                        del_head_lines.add(nl)
                                elif not raw.startswith("\\"):
                                    nl += 1
                if del_head_lines:
                    for c in enclosing_chunks(head_chunks, del_head_lines):
                        add_changed_chunk(c)
                    uncovered_del_head = {
                        ln
                        for ln in del_head_lines
                        if not any(c.start_line <= ln <= c.end_line for c in changed_chunks)
                    }
                    if uncovered_del_head:
                        for tc in enclosing_chunks(head_type_chunks, uncovered_del_head):
                            add_changed_chunk(tc)

        changed_chunks.sort(key=lambda c: c.start_line)

        for dchunk in deleted_chunks:
            dlabel = f"{path}#L{dchunk.start_line}-{dchunk.end_line} (deleted)"
            if dlabel in seen_labels:
                existing = seen_labels[dlabel]
                existing.source_files = existing.source_files | frozenset({path})
            else:
                dblock = ContextBlock(
                    label=dlabel,
                    text=dchunk.text,
                    tier=0,
                    must_include=True,
                    source_files=frozenset({path}),
                )
                seen_labels[dlabel] = dblock
                candidates.append(dblock)

            for hit in find_callers(root, dchunk.name, from_path=path, limit=max_callers_per_symbol):
                if (not has_head or filediff.is_deleted) and hit.path == path:
                    continue
                record_caller(hit, dchunk.name, path, promoted=True, deleted_target=True)

        all_base_chunks = base_chunks + [c for c in base_type_chunks if c not in base_chunks]
        for chunk in changed_chunks:
            base_match = find_by_name(all_base_chunks, chunk.name) if all_base_chunks else None
            changed_signature = bool(base_match and _signature(base_match) != _signature(chunk))
            if changed_signature:
                signature_changed_names.add(chunk.name)
                signature_changes.append(
                    SignatureChange(path, chunk.name, chunk.start_line, chunk.end_line)
                )

            sig_note = ": signature changed" if changed_signature else ""
            label = f"{path}#L{chunk.start_line}-{chunk.end_line} (changed{sig_note})"
            cspan = (path, chunk.start_line, chunk.end_line)
            if label in seen_labels:
                existing = seen_labels[label]
                existing.source_files = existing.source_files | frozenset({path})
            else:
                cblock = ContextBlock(
                    label=label,
                    text=chunk.text,
                    tier=0,
                    must_include=True,
                    source_files=frozenset({path}),
                )
                seen_labels[label] = cblock
                changed_blocks_by_span[cspan] = cblock
                candidates.append(cblock)

            for hit in find_callers(root, chunk.name, from_path=path, limit=max_callers_per_symbol):
                if hit.path == path and chunk.start_line <= hit.line <= chunk.end_line:
                    continue  # a call from inside the very function we already included
                record_caller(
                    hit,
                    chunk.name,
                    path,
                    promoted=(chunk.name in signature_changed_names),
                )

            if include_callees:
                # Only what the change adds: a call that was already there was
                # reviewed when it was written, and this is a bounded budget.
                added_in_chunk = {
                    n
                    for n in filediff.added
                    if chunk.start_line <= n <= chunk.end_line and n <= len(head_lines)
                }
                added_here = [head_lines[n - 1] for n in sorted(added_in_chunk)]
                resolved = 0
                callee_names = _callee_names(
                    added_here,
                    chunk.name,
                    source=head_source,
                    path=path,
                    target_lines=added_in_chunk,
                    parsed_ast=head_ast,
                )
                for name in callee_names[:_MAX_LOOKUPS_PER_CHUNK]:
                    if resolved >= max_callees_per_chunk:
                        break
                    definitions = lookup_definitions(name)
                    if len(definitions) != 1:
                        continue  # no definition, or several: guessing which is worse than silence
                    definition = definitions[0]
                    callee = files.chunk_at(definition.path, definition.line, innermost=True)
                    if callee is None or callee.name != name:
                        callee = files.type_chunk_at(definition.path, definition.line)
                    if callee is None or callee.name != name:
                        continue
                    callee_label = (
                        f"{definition.path}#L{callee.start_line}-{callee.end_line} "
                        f"(callee of {chunk.name})"
                    )
                    callee_span = (definition.path, callee.start_line, callee.end_line)
                    if callee_label in seen_labels:
                        existing = seen_labels[callee_label]
                        existing.source_files = existing.source_files | frozenset({path})
                        continue
                    resolved += 1
                    callee_block = ContextBlock(
                        label=callee_label,
                        text=callee.text,
                        tier=2,
                        source_files=frozenset({path}),
                    )
                    seen_labels[callee_label] = callee_block
                    callee_candidates.append((callee_span, callee_block))

                # Also surface uniquely-defined class/struct/interface definitions referenced by this chunk.
                resolved_types = 0
                for tname in _referenced_type_names(head_source, path, chunk, parsed_ast=head_ast)[
                    :_MAX_LOOKUPS_PER_CHUNK
                ]:
                    if resolved_types >= max_callees_per_chunk:
                        break
                    definitions = lookup_definitions(tname)
                    if len(definitions) != 1:
                        continue
                    defn = definitions[0]
                    tchunk = files.type_chunk_at(defn.path, defn.line)
                    if tchunk is None or tchunk.name != tname:
                        tchunk = files.chunk_at(defn.path, defn.line, innermost=True)
                    if tchunk is None or tchunk.name != tname:
                        continue
                    tlabel = (
                        f"{defn.path}#L{tchunk.start_line}-{tchunk.end_line} "
                        f"(type referenced by {chunk.name})"
                    )
                    tspan = (defn.path, tchunk.start_line, tchunk.end_line)
                    if tlabel in seen_labels:
                        existing = seen_labels[tlabel]
                        existing.source_files = existing.source_files | frozenset({path})
                        continue
                    resolved_types += 1
                    tblock = ContextBlock(
                        label=tlabel,
                        text=tchunk.text,
                        tier=2,
                        source_files=frozenset({path}),
                    )
                    seen_labels[tlabel] = tblock
                    callee_candidates.append((tspan, tblock))

    # Callers further out. Each step searches for the callers of the previous
    # step's callers, so the number of searches is capped for the whole review.
    indirect_candidates: list[tuple[Span, ContextBlock]] = []
    searches = 0
    frontier = list(frontier_by_span.values())
    for hop in range(2, caller_depth + 1):
        next_frontier_by_span: dict[Span, tuple[str, CodeChunk, str, set[str]]] = {}
        for via_path, via, origin, origin_files in frontier:
            if searches >= _MAX_INDIRECT_SEARCHES:
                break
            searches += 1
            for hit in find_callers(root, via.name, from_path=via_path, limit=max_indirect_callers):
                if hit.path == via_path and via.start_line <= hit.line <= via.end_line:
                    continue  # the function calling itself
                outer = files.chunk_at(hit.path, hit.line)
                if outer is None:
                    continue
                label = (
                    f"{hit.path}#L{outer.start_line}-{outer.end_line} "
                    f"(caller of {via.name}, {hop} hops from {origin})"
                )
                ospan = (hit.path, outer.start_line, outer.end_line)
                if label in seen_labels:
                    existing = seen_labels[label]
                    existing.source_files = existing.source_files | frozenset(origin_files)
                else:
                    oblock = ContextBlock(
                        label=label,
                        text=outer.text,
                        tier=hop + 1,
                        source_files=frozenset(origin_files),
                    )
                    seen_labels[label] = oblock
                    indirect_candidates.append((ospan, oblock))
                if ospan in next_frontier_by_span:
                    next_frontier_by_span[ospan][3].update(origin_files)
                else:
                    next_frontier_by_span[ospan] = (hit.path, outer, origin, set(origin_files))
        frontier = list(next_frontier_by_span.values())

    # One function must not be sent twice under two labels. A changed function
    # that also calls the changed symbol would otherwise appear as changed code
    # and again as its own caller; a callee can be a function that is changed in
    # this very pull request; a caller two steps out can already be a direct
    # caller. The earlier, higher-priority block already carries the text, so
    # the copy adds nothing but cost — merge `source_files` so every changed
    # file that pulled it in keeps its association.
    block_by_span: dict[Span, ContextBlock] = dict(changed_blocks_by_span)
    for group in (caller_candidates, callee_candidates, indirect_candidates):
        for span, block in group:
            if span in block_by_span:
                existing = block_by_span[span]
                existing.source_files = existing.source_files | block.source_files
                continue
            block_by_span[span] = block
            candidates.append(block)

    # Pack by priority: must-include first, then tier, then declaration order
    # (stable sort preserves that). Degrade optional callers to header-only
    # before dropping them outright; must-include blocks are never dropped —
    # the honesty principle is "budget can shrink detail, never hide the fact
    # that this code exists."
    candidates.sort(key=lambda b: (not b.must_include, b.tier))

    ctx = ReviewContext(signature_changes=signature_changes)
    for block in candidates:
        if ctx.estimated_tokens + block.tokens <= budget_tokens or block.must_include:
            ctx.blocks.append(block)
            ctx.estimated_tokens += block.tokens
            continue

        degraded_text = block.text.splitlines()[0] if block.text else ""
        degraded = ContextBlock(
            label=block.label + " [truncated to fit the context budget]",
            text=degraded_text,
            tier=block.tier,
            must_include=block.must_include,
            source_files=block.source_files,
        )
        if ctx.estimated_tokens + degraded.tokens <= budget_tokens:
            ctx.blocks.append(degraded)
            ctx.estimated_tokens += degraded.tokens
            ctx.cut.append(block.label + " (degraded to signature only)")
        else:
            ctx.cut.append(block.label + " (dropped)")

    return ctx

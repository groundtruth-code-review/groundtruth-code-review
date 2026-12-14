"""Findings the parser can prove, with no model involved.

The usual way a claim reaches a pull request is: a model proposes it, a
second model agrees. For one common class of claim that is the weaker
route, because the answer is mechanical. "This function now needs another
argument, and that caller still passes one" is not a matter of opinion: it
is true or false of the two syntax trees. So when a function's signature
changed (or a top-level function was deleted), this module takes each place
that calls it and asks the one question a language answers exactly -- could
this call bind to the new parameter list? If not, and it *could* have bound
to the old one, this change broke it, and that is a finding with its
evidence attached.

Nothing is executed. The repository's code is only ever parsed, never run,
which matters here: a review runs inside your CI with your secrets, and
running a pull request's own tooling there means running whatever the pull
request put in it.

What keeps this honest is how much it declines to say. Name search finds
text that looks like a call, not the function it calls, so a proof is only
attempted when the call can be tied to the function:

  * the repository defines the name exactly once (or zero times for deleted
    functions); two same-named functions and a call that is wrong for one
    may be right for the other;
  * a call from another file must import that name (or package, in Go) from
    the changed file's own module -- a bare `loads(x)` that came from
    `json` is not our `loads`;
  * a Python method is only checked against `self.name(...)` in its own
    file, since `obj.name(...)` could be any object's method;
  * a call using `*args` / `**kwargs` / `...spread` / `xs...` is skipped
    (its shape is unknown);
  * a call that was already incompatible with the old signature is skipped,
    because this change didn't break it.

Supports Python, TypeScript/JavaScript, and Go. Anything else produces no
proof, which is the same as today: the model still proposes, and the second
model still decides.
"""

from __future__ import annotations

import logging
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .context_engine import DiffMap, FileDiff, SignatureChange, count_definitions, find_callers
from .quality_gate import Finding, Severity

try:
    import tree_sitter_language_pack as tslp
except ImportError:  # pragma: no cover - the dependency is required in practice
    tslp = None

logger = logging.getLogger(__name__)

_CALLERS_TO_CHECK = 20
_SITES_LISTED = 3
# Not 1.0. The parse is exact, but tying a call to the function it names is
# still done by name and import, and a number that admits that is the honest one.
_CONFIDENCE = 0.95

_EXT_LANGUAGE = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".js": "javascript",
    ".jsx": "javascript",
    ".go": "go",
}
_TS_JS_LANGS = frozenset({"typescript", "tsx", "javascript"})
_JS_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
_GO_MOD_RE = re.compile(r"^\s*module\s+(\S+)", re.MULTILINE)

_parsers: dict[str, object] = {}


@dataclass(frozen=True)
class _Point:
    row: int
    column: int


class _AstNode:
    """Uniform wrapper over classic `tree_sitter` Python nodes and
    `tree-sitter-language-pack` 1.8+ Rust-style nodes.
    """

    __slots__ = ("_node", "_source_bytes", "_is_rust")

    def __init__(self, node, source_bytes: bytes) -> None:
        self._node = node
        self._source_bytes = source_bytes
        self._is_rust = callable(getattr(node, "kind", None))

    def _wrap(self, node) -> _AstNode | None:
        return None if node is None else _AstNode(node, self._source_bytes)

    @property
    def type(self) -> str:
        return self._node.kind() if self._is_rust else self._node.type

    @property
    def is_named(self) -> bool:
        val = self._node.is_named
        return bool(val() if callable(val) else val)

    @property
    def start_byte(self) -> int:
        val = self._node.start_byte
        return val() if callable(val) else val

    @property
    def end_byte(self) -> int:
        val = self._node.end_byte
        return val() if callable(val) else val

    @property
    def start_point(self) -> _Point:
        pt = self._node.start_position() if self._is_rust else self._node.start_point
        return _Point(pt.row, pt.column)

    @property
    def end_point(self) -> _Point:
        pt = self._node.end_position() if self._is_rust else self._node.end_point
        return _Point(pt.row, pt.column)

    @property
    def start_row(self) -> int:
        return self.start_point.row

    @property
    def end_row(self) -> int:
        return self.end_point.row

    @property
    def text(self) -> str:
        if not self._is_rust and hasattr(self._node, "text"):
            raw = self._node.text
            return raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
        return self._source_bytes[self.start_byte : self.end_byte].decode("utf-8", errors="replace")

    @property
    def children(self) -> list[_AstNode]:
        if self._is_rust:
            return [
                _AstNode(self._node.child(i), self._source_bytes)
                for i in range(self._node.child_count())
            ]
        return [_AstNode(c, self._source_bytes) for c in self._node.children]

    @property
    def named_children(self) -> list[_AstNode]:
        if self._is_rust:
            return [
                _AstNode(self._node.named_child(i), self._source_bytes)
                for i in range(self._node.named_child_count())
            ]
        return [_AstNode(c, self._source_bytes) for c in self._node.named_children]

    @property
    def parent(self) -> _AstNode | None:
        raw = self._node.parent() if callable(getattr(self._node, "parent", None)) else self._node.parent
        return self._wrap(raw)

    def child_by_field_name(self, name: str) -> _AstNode | None:
        return self._wrap(self._node.child_by_field_name(name))

    def children_by_field_name(self, name: str) -> list[_AstNode]:
        if not self._is_rust and hasattr(self._node, "children_by_field_name"):
            return [_AstNode(c, self._source_bytes) for c in self._node.children_by_field_name(name)]
        cursor = self._node.walk()
        if not cursor.goto_first_child():
            return []
        matches: list[_AstNode] = []
        while True:
            if cursor.field_name() == name:
                matches.append(_AstNode(cursor.node(), self._source_bytes))
            if not cursor.goto_next_sibling():
                break
        return matches


def _language_for_path(path: str) -> str | None:
    return _EXT_LANGUAGE.get(Path(path).suffix.lower())


def _same_language_family(lang_a: str | None, lang_b: str | None) -> bool:
    if lang_a is None or lang_b is None:
        return False
    return lang_a == lang_b or (lang_a in _TS_JS_LANGS and lang_b in _TS_JS_LANGS)


def _get_parser(language: str = "python"):
    if language in _parsers:
        return _parsers[language]
    if tslp is None:
        return None
    try:
        if not tslp.has_language(language):
            tslp.download([language])
        parser = tslp.get_parser(language)
        _parsers[language] = parser
        return parser
    except Exception:
        logger.debug("proof_parser_unavailable language=%s", language)
        return None


def _python_parser():
    return _get_parser("python")


def _parse(source: str, language: str = "python") -> _AstNode | None:
    parser = _get_parser(language)
    if parser is None:
        return None
    source_bytes = source.encode("utf-8")
    try:
        tree = parser.parse(source)
    except TypeError:
        try:
            tree = parser.parse(source_bytes)
        except Exception:
            return None
    except Exception:
        return None
    root_attr = getattr(tree, "root_node", None)
    root = root_attr() if callable(root_attr) else root_attr
    return _AstNode(root, source_bytes) if root is not None else None


def _text(node: _AstNode | None) -> str:
    if node is None:
        return ""
    raw = node.text
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return raw


def _strip_quotes(text: str) -> str:
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"', "`"):
        return text[1:-1]
    return text


# ----------------------------------------------------------------- parameters


@dataclass(frozen=True)
class Param:
    name: str
    kind: str  # "posonly" | "pos" | "kwonly" | "varargs" | "varkw"
    has_default: bool


def _params(fn: _AstNode) -> list[Param] | None:
    """The parameter list of a Python `function_definition`, or None when it
    has a shape this module does not recognise -- saying nothing beats guessing.
    """
    node = fn.child_by_field_name("parameters")
    if node is None:
        return None
    out: list[Param] = []
    after_star = False
    for child in node.named_children:
        kind = child.type
        plain = "kwonly" if after_star else "pos"
        if kind == "comment":
            continue
        if kind == "identifier":
            out.append(Param(_text(child), plain, False))
        elif kind in ("default_parameter", "typed_default_parameter"):
            out.append(Param(_text(child.child_by_field_name("name")), plain, True))
        elif kind == "typed_parameter":
            inner = next(
                (
                    c
                    for c in child.named_children
                    if c.type in ("identifier", "list_splat_pattern", "dictionary_splat_pattern")
                ),
                None,
            )
            if inner is None:
                return None
            if inner.type == "identifier":
                out.append(Param(_text(inner), plain, False))
            elif inner.type == "list_splat_pattern":
                out.append(Param(_text(inner).lstrip("*").strip(), "varargs", False))
                after_star = True
            else:
                out.append(Param(_text(inner).lstrip("*").strip(), "varkw", False))
        elif kind == "list_splat_pattern":
            out.append(Param(_text(child).lstrip("*").strip(), "varargs", False))
            after_star = True
        elif kind == "dictionary_splat_pattern":
            out.append(Param(_text(child).lstrip("*").strip(), "varkw", False))
        elif kind == "keyword_separator":
            after_star = True
        elif kind == "positional_separator":
            out = [Param(p.name, "posonly" if p.kind == "pos" else p.kind, p.has_default) for p in out]
        else:
            return None
    return out


def _drop_receiver(params: list[Param]) -> list[Param]:
    """`self` is bound by the call itself, so it is not something a caller passes."""
    if params and params[0].kind in ("pos", "posonly"):
        return params[1:]
    return params


def _ts_params(fn: _AstNode) -> list[Param] | None:
    """Parameter list for TS/JS `function_declaration` or `arrow_function`."""
    params_node = fn.child_by_field_name("parameters")
    if params_node is None:
        single = fn.child_by_field_name("parameter")
        if single is not None and single.type == "identifier":
            return [Param(_text(single), "pos", False)]
        return None
    out: list[Param] = []
    for child in params_node.named_children:
        kind = child.type
        if kind == "comment":
            continue
        if kind == "identifier":
            out.append(Param(_text(child), "pos", False))
        elif kind == "assignment_pattern":
            left = child.child_by_field_name("left")
            if left is None or left.type != "identifier":
                return None
            out.append(Param(_text(left), "pos", True))
        elif kind == "rest_pattern":
            ident = next((c for c in child.named_children if c.type == "identifier"), None)
            if ident is None:
                return None
            out.append(Param(_text(ident), "varargs", False))
        elif kind == "required_parameter":
            pattern = child.child_by_field_name("pattern")
            if pattern is None:
                return None
            has_default = child.child_by_field_name("value") is not None
            if pattern.type == "identifier":
                out.append(Param(_text(pattern), "pos", has_default))
            elif pattern.type == "rest_pattern":
                ident = next((c for c in pattern.named_children if c.type == "identifier"), None)
                if ident is None:
                    return None
                out.append(Param(_text(ident), "varargs", False))
            else:
                return None
        elif kind == "optional_parameter":
            pattern = child.child_by_field_name("pattern")
            if pattern is None or pattern.type != "identifier":
                return None
            out.append(Param(_text(pattern), "pos", True))
        else:
            return None
    return out


def _go_params(fn: _AstNode) -> list[Param] | None:
    """Parameter list for Go `function_declaration`, expanding grouped names."""
    params_node = fn.child_by_field_name("parameters")
    if params_node is None:
        return None
    out: list[Param] = []
    for child in params_node.named_children:
        kind = child.type
        if kind == "comment":
            continue
        if kind == "parameter_declaration":
            names = child.children_by_field_name("name")
            if names:
                for nm in names:
                    out.append(Param(_text(nm), "pos", False))
            elif child.child_by_field_name("type") is not None:
                out.append(Param("_", "pos", False))
            else:
                return None
        elif kind == "variadic_parameter_declaration":
            nm = child.child_by_field_name("name")
            out.append(Param(_text(nm) if nm is not None else "_", "varargs", False))
        else:
            return None
    return out


# ---------------------------------------------------------------- binding


@dataclass(frozen=True)
class CallShape:
    positional: int
    keywords: tuple[str, ...]


def _call_shape(call: _AstNode) -> CallShape | None:
    """How a Python call passes its arguments, or None when that is not knowable
    from the text (`*args`, `**kwargs`).
    """
    args = call.child_by_field_name("arguments")
    if args is None:
        return None
    if args.type == "generator_expression":  # f(x for x in y): one argument
        return CallShape(1, ())
    positional = 0
    keywords: list[str] = []
    for arg in args.named_children:
        if arg.type == "comment":
            continue
        if arg.type in ("list_splat", "dictionary_splat"):
            return None
        if arg.type == "keyword_argument":
            keywords.append(_text(arg.child_by_field_name("name")))
        else:
            positional += 1
    return CallShape(positional, tuple(keywords))


def _ts_call_shape(call: _AstNode) -> CallShape | None:
    args = call.child_by_field_name("arguments")
    if args is None or args.type != "arguments":
        return None
    positional = 0
    for arg in args.named_children:
        if arg.type == "comment":
            continue
        if arg.type == "spread_element":
            return None
        positional += 1
    return CallShape(positional, ())


def _go_call_shape(call: _AstNode) -> CallShape | None:
    args = call.child_by_field_name("arguments")
    if args is None or args.type != "argument_list":
        return None
    positional = 0
    for arg in args.named_children:
        if arg.type == "comment":
            continue
        if arg.type == "variadic_argument":
            return None
        positional += 1
    return CallShape(positional, ())


def _bind(name: str, params: list[Param], shape: CallShape) -> str | None:
    """Why this call cannot bind to these parameters, in a clause that
    follows "the call" -- or None when it binds.
    """
    positional_slots = [p for p in params if p.kind in ("posonly", "pos")]
    has_varargs = any(p.kind == "varargs" for p in params)
    has_varkw = any(p.kind == "varkw" for p in params)

    if shape.positional > len(positional_slots) and not has_varargs:
        limit = len(positional_slots)
        bound = "at most " if any(p.has_default for p in positional_slots) else ""
        return (
            f"passes {shape.positional} positional argument{'s' if shape.positional != 1 else ''}, "
            f"but {name} takes {bound}{limit}"
        )

    bound_names = {p.name for p in positional_slots[: shape.positional]}
    by_name = {p.name: p for p in params if p.kind in ("pos", "kwonly")}
    for keyword in shape.keywords:
        target = by_name.get(keyword)
        if target is None:
            if has_varkw:
                continue
            return f"passes unknown keyword '{keyword}'"
        if target.name in bound_names:
            return f"passes '{keyword}' twice, positionally and by keyword"
        bound_names.add(target.name)

    missing = [
        p.name
        for p in params
        if p.kind in ("posonly", "pos", "kwonly") and not p.has_default and p.name not in bound_names
    ]
    if missing:
        listed = ", ".join(f"'{m}'" for m in missing)
        return f"does not pass required argument{'s' if len(missing) != 1 else ''} {listed}"
    return None


# --------------------------------------------------------------- syntax walks


def _walk(root: _AstNode):
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.children))


def _function_defs(root: _AstNode, name: str) -> list[_AstNode]:
    return [
        n
        for n in _walk(root)
        if n.type == "function_definition" and _text(n.child_by_field_name("name")) == name
    ]


def _enclosing_class(node: _AstNode) -> str | None:
    """Name of the innermost class a node sits in, or None for module level."""
    parent = node.parent
    while parent is not None:
        if parent.type == "class_definition":
            return _text(parent.child_by_field_name("name"))
        parent = parent.parent
    return None


def _decorated(fn: _AstNode) -> bool:
    return fn.parent is not None and fn.parent.type == "decorated_definition"


def _is_py_top_level(fn: _AstNode) -> bool:
    parent = fn.parent
    if parent is None:
        return False
    if parent.type == "module":
        return True
    return (
        parent.type == "decorated_definition"
        and parent.parent is not None
        and parent.parent.type == "module"
    )


def _ts_is_module_level(node: _AstNode) -> bool:
    parent = node.parent
    while parent is not None:
        if parent.type == "program":
            return True
        if parent.type not in ("export_statement", "lexical_declaration"):
            return False
        parent = parent.parent
    return False


def _ts_function_defs(root: _AstNode, name: str) -> list[tuple[_AstNode, _AstNode]]:
    """Return `(decl_node, fn_node)` pairs for TS/JS `function_declaration` and
    `lexical_declaration`/`variable_declarator` arrow functions named `name`.
    """
    defs: list[tuple[_AstNode, _AstNode]] = []
    for node in _walk(root):
        if node.type == "function_declaration":
            if _text(node.child_by_field_name("name")) == name and _ts_is_module_level(node):
                defs.append((node, node))
        elif node.type == "variable_declarator":
            val = node.child_by_field_name("value")
            if (
                val is not None
                and val.type == "arrow_function"
                and _text(node.child_by_field_name("name")) == name
                and node.parent is not None
                and node.parent.type == "lexical_declaration"
                and _ts_is_module_level(node.parent)
            ):
                defs.append((node, val))
    return defs


def _ts_has_overload(root: _AstNode, name: str) -> bool:
    return any(
        n.type == "function_signature" and _text(n.child_by_field_name("name")) == name
        for n in _walk(root)
    )


def _go_function_defs(root: _AstNode, name: str) -> list[_AstNode]:
    return [
        n
        for n in _walk(root)
        if n.type == "function_declaration" and _text(n.child_by_field_name("name")) == name
    ]


def _go_package_name(root: _AstNode) -> str | None:
    for child in root.named_children:
        if child.type == "package_clause":
            for sub in child.named_children:
                if sub.type == "package_identifier":
                    return _text(sub)
    return None


def _calls_on_line(root: _AstNode, line: int, name: str) -> list[tuple[_AstNode, str, str]]:
    """Python calls to `name` that cover a 1-indexed line, as (node, form, receiver):
    form is "bare" for `name(...)` and "attr" for `<expr>.name(...)`.
    """
    found = []
    for node in _walk(root):
        if node.type != "call":
            continue
        if not (node.start_point.row <= line - 1 <= node.end_point.row):
            continue
        callee = node.child_by_field_name("function")
        if callee is None:
            continue
        if callee.type == "identifier" and _text(callee) == name:
            found.append((node, "bare", ""))
        elif callee.type == "attribute" and _text(callee.child_by_field_name("attribute")) == name:
            found.append((node, "attr", _text(callee.child_by_field_name("object"))))
    return found


def _ts_calls_on_line(root: _AstNode, line: int, name: str) -> list[_AstNode]:
    found: list[_AstNode] = []
    for node in _walk(root):
        if node.type != "call_expression":
            continue
        if not (node.start_row <= line - 1 <= node.end_row):
            continue
        callee = node.child_by_field_name("function")
        if callee is not None and callee.type == "identifier" and _text(callee) == name:
            found.append(node)
    return found


def _go_calls_on_line(
    root: _AstNode,
    line: int,
    name: str,
    allows_bare: bool,
    qualifiers: set[str],
) -> list[_AstNode]:
    found: list[_AstNode] = []
    for node in _walk(root):
        if node.type != "call_expression":
            continue
        if not (node.start_row <= line - 1 <= node.end_row):
            continue
        callee = node.child_by_field_name("function")
        if callee is None:
            continue
        if allows_bare and callee.type == "identifier" and _text(callee) == name:
            found.append(node)
        elif qualifiers and callee.type == "selector_expression":
            operand = callee.child_by_field_name("operand")
            field = callee.child_by_field_name("field")
            if (
                operand is not None
                and operand.type == "identifier"
                and _text(operand) in qualifiers
                and field is not None
                and _text(field) == name
            ):
                found.append(node)
    return found


def _imports_name(root: _AstNode, name: str, target_path: str) -> bool:
    """Does this Python file bring `name` in from the changed file's own module?"""
    target = Path(target_path)
    stem = target.parent.name if target.stem == "__init__" else target.stem
    for node in _walk(root):
        if node.type != "import_from_statement":
            continue
        module = node.child_by_field_name("module_name")
        if module is None or _text(module).rsplit(".", 1)[-1] != stem:
            continue
        for imported in node.children_by_field_name("name"):
            if imported.type == "dotted_name" and _text(imported) == name:
                return True
    return False


def _strip_js_ext(path: str) -> str:
    for ext in _JS_EXTENSIONS:
        if path.endswith(ext):
            return path[: -len(ext)]
    return path


def _ts_module_matches(source_str: str, target_path: str, caller_path: str) -> bool:
    if not source_str:
        return False
    norm_source = source_str.replace("\\", "/")
    target_norm = _strip_js_ext(PurePosixPath(target_path.replace("\\", "/")).as_posix())
    if norm_source.startswith("."):
        caller_dir = PurePosixPath(caller_path.replace("\\", "/")).parent.as_posix()
        joined = posixpath.normpath(posixpath.join(caller_dir, norm_source))
        resolved = _strip_js_ext(joined)
        if resolved == target_norm:
            return True
        if PurePosixPath(target_norm).name == "index":
            return resolved == PurePosixPath(target_norm).parent.as_posix()
        return False
    source_no_ext = _strip_js_ext(norm_source).rstrip("/")
    target_stem = (
        PurePosixPath(target_norm).parent.name
        if PurePosixPath(target_norm).name == "index"
        else PurePosixPath(target_norm).name
    )
    return source_no_ext.rsplit("/", 1)[-1] == target_stem


def _ts_imports_name(root: _AstNode, name: str, target_path: str, caller_path: str) -> bool:
    """Does this TS/JS file import `name` from `target_path`?"""
    for node in _walk(root):
        if node.type != "import_statement":
            continue
        if any(not c.is_named and _text(c) == "type" for c in node.children):
            continue
        source = node.child_by_field_name("source")
        if source is None:
            continue
        if not _ts_module_matches(_strip_quotes(_text(source)), target_path, caller_path):
            continue
        for child in node.named_children:
            if child.type != "import_clause":
                continue
            for clause_child in child.named_children:
                if clause_child.type == "identifier" and _text(clause_child) == name:
                    return True
                if clause_child.type == "named_imports":
                    for spec in clause_child.named_children:
                        if spec.type != "import_specifier":
                            continue
                        spec_name = spec.child_by_field_name("name")
                        alias = spec.child_by_field_name("alias")
                        if alias is None and spec_name is not None and _text(spec_name) == name:
                            return True
    return False


def _go_root_module_name(repo_root: Path) -> str | None:
    gomod = repo_root / "go.mod"
    try:
        text = gomod.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    m = _GO_MOD_RE.search(text)
    return m.group(1) if m else None


def _go_import_qualifiers(
    caller_root: _AstNode,
    caller_path: str,
    target_path: str,
    target_pkg: str | None,
    repo_root: Path,
) -> tuple[bool, set[str]]:
    """Return `(allows_bare, package_qualifiers)` for calling into `target_path`'s Go package."""
    caller_dir = PurePosixPath(caller_path.replace("\\", "/")).parent.as_posix()
    target_dir = PurePosixPath(target_path.replace("\\", "/")).parent.as_posix()

    allows_bare = False
    if caller_dir == target_dir:
        caller_pkg = _go_package_name(caller_root)
        if caller_pkg is None or target_pkg is None or caller_pkg == target_pkg:
            allows_bare = True

    qualifiers: set[str] = set()
    root_mod: str | None = None
    checked_mod = False

    for node in _walk(caller_root):
        if node.type != "import_spec":
            continue
        path_node = node.child_by_field_name("path")
        if path_node is None:
            continue
        imp_path = _strip_quotes(_text(path_node)).strip("/")
        if not imp_path:
            continue

        if target_dir != ".":
            matches = imp_path == target_dir or imp_path.endswith("/" + target_dir)
        else:
            if not checked_mod:
                root_mod = _go_root_module_name(repo_root)
                checked_mod = True
            if root_mod is not None:
                matches = imp_path == root_mod
            else:
                matches = bool(
                    target_pkg and target_pkg != "main" and imp_path.rsplit("/", 1)[-1] == target_pkg
                )

        if not matches:
            continue

        alias = node.child_by_field_name("name")
        if alias is None:
            qualifiers.add(target_pkg or imp_path.rsplit("/", 1)[-1])
        elif alias.type == "dot":
            allows_bare = True
        elif alias.type != "blank_identifier":
            qualifiers.add(_text(alias))

    return allows_bare, qualifiers


def _anchor(
    decl_node: _AstNode, fn_node: _AstNode, source_lines: list[str], added: set[int]
) -> tuple[int, str]:
    """Where the finding sits: the first changed line of the signature, so it
    lands inside the diff even when the caller it concerns is in another file.
    """
    params = fn_node.child_by_field_name("parameters") or fn_node.child_by_field_name("parameter")
    first = decl_node.start_point.row + 1
    last = (params.end_point.row if params is not None else decl_node.start_point.row) + 1
    for line in range(first, last + 1):
        if line in added:
            return line, source_lines[line - 1].strip()
    return first, source_lines[first - 1].strip()


def _one_line(text: str, limit: int = 90) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


# ------------------------------------------------------------------- the check


def _load_caller_tree(
    repo_root: Path,
    caller_path: str,
    caller_lang: str,
    trees: dict[str, _AstNode | None],
    head_sources: dict[str, str] | None = None,
) -> _AstNode | None:
    if caller_path in trees:
        return trees[caller_path]
    src = head_sources.get(caller_path) if head_sources else None
    if src is None:
        try:
            src = (repo_root / caller_path).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            trees[caller_path] = None
            return None
    trees[caller_path] = _parse(src, caller_lang)
    return trees[caller_path]


def _verified_calls_for_hit(
    repo_root: Path,
    target_path: str,
    target_lang: str,
    name: str,
    hit_path: str,
    hit_line: int,
    caller_root: _AstNode,
    is_method: bool,
    target_pkg: str | None,
) -> list[_AstNode]:
    """Return AST call nodes on `hit_line` in `caller_root` that resolve to `name` in `target_path`."""
    if target_lang == "python":
        matched: list[_AstNode] = []
        for call, form, receiver in _calls_on_line(caller_root, hit_line, name):
            if is_method:
                if form != "attr" or receiver not in ("self", "cls") or hit_path != target_path:
                    continue
            else:
                if form != "bare":
                    continue
                if hit_path != target_path and not _imports_name(caller_root, name, target_path):
                    continue
            matched.append(call)
        return matched

    if target_lang in _TS_JS_LANGS:
        if hit_path != target_path and not _ts_imports_name(caller_root, name, target_path, hit_path):
            return []
        return _ts_calls_on_line(caller_root, hit_line, name)

    if target_lang == "go":
        allows_bare, qualifiers = _go_import_qualifiers(
            caller_root, hit_path, target_path, target_pkg, repo_root
        )
        if not allows_bare and not qualifiers:
            return []
        return _go_calls_on_line(caller_root, hit_line, name, allows_bare, qualifiers)

    return []


def _break_sites(
    repo_root: Path,
    change: SignatureChange,
    lang: str,
    new_params: list[Param],
    old_params: list[Param],
    is_method: bool,
    head_root: _AstNode,
    head_sources: dict[str, str],
) -> list[tuple[str, int, str, str]]:
    """(path, line, call text, reason) for each call this change broke."""
    sites: list[tuple[str, int, str, str]] = []
    seen: set[tuple[str, int]] = set()
    trees: dict[str, _AstNode | None] = {change.path: head_root}
    target_pkg = _go_package_name(head_root) if lang == "go" else None

    for hit in find_callers(repo_root, change.name, from_path=change.path, limit=_CALLERS_TO_CHECK):
        caller_lang = _language_for_path(hit.path)
        if not _same_language_family(lang, caller_lang):
            continue
        assert caller_lang is not None
        caller_root = _load_caller_tree(repo_root, hit.path, caller_lang, trees, head_sources)
        if caller_root is None:
            continue

        for call in _verified_calls_for_hit(
            repo_root,
            change.path,
            lang,
            change.name,
            hit.path,
            hit.line,
            caller_root,
            is_method,
            target_pkg,
        ):
            key = (hit.path, call.start_byte)
            if key in seen:
                continue
            seen.add(key)

            if lang == "python":
                shape = _call_shape(call)
            elif lang in _TS_JS_LANGS:
                shape = _ts_call_shape(call)
            else:
                shape = _go_call_shape(call)
            if shape is None:
                continue

            reason = _bind(change.name, new_params, shape)
            if reason is None:
                continue
            if _bind(change.name, old_params, shape) is not None:
                continue  # already broken before this change; not this change's doing
            sites.append((hit.path, call.start_point.row + 1, _one_line(_text(call)), reason))
    return sites


def _format_site_proof(sites: list[tuple[str, int, str, str]]) -> tuple[str, str]:
    """Return `(summary_suffix, proof_str)` for signature break sites."""
    shown = "; ".join(f"{p}:{n} `{c}` {r}" for p, n, c, r in sites[:_SITES_LISTED])
    proof = f"Checked by parsing, not by a model: {shown}"
    if len(sites) > _SITES_LISTED:
        proof += f"; and {len(sites) - _SITES_LISTED} more"
    more = len(sites) - 1
    suffix = f" (and {more} more call site{'s' if more != 1 else ''})" if more else ""
    return suffix, proof


def prove_signature_breaks(
    repo_root: Path | str,
    changes: list[SignatureChange],
    diffmap: DiffMap,
    head_sources: dict[str, str],
    base_sources: dict[str, str],
) -> list[Finding]:
    """One finding per changed function that now has a call it can't accept.

    Never raises: a parse that fails or a search that errors means no proof
    for that function, which leaves the review exactly as it was.
    """
    root = Path(repo_root)
    findings: list[Finding] = []
    for change in changes:
        lang = _language_for_path(change.path)
        if lang is None or change.name.startswith("__"):
            continue
        try:
            finding = _prove_one(root, change, lang, diffmap, head_sources, base_sources)
        except Exception as exc:  # a proof is a bonus; it must never cost the review
            logger.warning("proof_failed file=%s name=%s error=%s", change.path, change.name, exc)
            continue
        if finding is not None:
            findings.append(finding)
    return findings


def _extract_signature_pair(
    head_root: _AstNode,
    base_root: _AstNode,
    change: SignatureChange,
    lang: str,
) -> tuple[_AstNode, _AstNode, list[Param], list[Param], bool] | None:
    """Return `(decl_node, fn_node, new_params, old_params, is_method)` or None."""
    if lang == "python":
        head_fns = [
            f
            for f in _function_defs(head_root, change.name)
            if change.start_line - 1 <= f.start_point.row <= change.end_line - 1
        ]
        if len(head_fns) != 1:
            return None
        head_fn = head_fns[0]
        head_class = _enclosing_class(head_fn)
        base_fns = [f for f in _function_defs(base_root, change.name) if _enclosing_class(f) == head_class]
        if len(base_fns) != 1:
            return None
        base_fn = base_fns[0]
        if _decorated(head_fn) or _decorated(base_fn):
            return None  # staticmethod / classmethod / property / wrappers change what a call means
        is_method = head_class is not None
        new_params, old_params = _params(head_fn), _params(base_fn)
        if new_params is None or old_params is None:
            return None
        if is_method:
            new_params, old_params = _drop_receiver(new_params), _drop_receiver(old_params)
        return head_fn, head_fn, new_params, old_params, is_method

    if lang in _TS_JS_LANGS:
        if _ts_has_overload(head_root, change.name) or _ts_has_overload(base_root, change.name):
            return None
        head_defs = [
            (decl, fn)
            for decl, fn in _ts_function_defs(head_root, change.name)
            if change.start_line - 1 <= decl.start_row <= change.end_line - 1
        ]
        base_defs = _ts_function_defs(base_root, change.name)
        if len(head_defs) != 1 or len(base_defs) != 1:
            return None
        head_decl, head_fn = head_defs[0]
        _, base_fn = base_defs[0]
        new_params, old_params = _ts_params(head_fn), _ts_params(base_fn)
        if new_params is None or old_params is None:
            return None
        return head_decl, head_fn, new_params, old_params, False

    if lang == "go":
        head_fns = [
            f
            for f in _go_function_defs(head_root, change.name)
            if change.start_line - 1 <= f.start_row <= change.end_line - 1
        ]
        base_fns = _go_function_defs(base_root, change.name)
        if len(head_fns) != 1 or len(base_fns) != 1:
            return None
        new_params, old_params = _go_params(head_fns[0]), _go_params(base_fns[0])
        if new_params is None or old_params is None:
            return None
        return head_fns[0], head_fns[0], new_params, old_params, False

    return None


def _prove_one(
    root: Path,
    change: SignatureChange,
    lang: str,
    diffmap: DiffMap,
    head_sources: dict[str, str],
    base_sources: dict[str, str],
) -> Finding | None:
    head_src, base_src = head_sources.get(change.path), base_sources.get(change.path)
    if not head_src or not base_src:
        return None
    head_root, base_root = _parse(head_src, lang), _parse(base_src, lang)
    if head_root is None or base_root is None:
        return None

    extracted = _extract_signature_pair(head_root, base_root, change, lang)
    if extracted is None:
        return None
    decl_node, fn_node, new_params, old_params, is_method = extracted

    if count_definitions(root, change.name) != 1:
        return None

    sites = _break_sites(root, change, lang, new_params, old_params, is_method, head_root, head_sources)
    if not sites:
        return None

    added = diffmap[change.path].added if change.path in diffmap else set()
    line, quoted = _anchor(decl_node, fn_node, head_src.splitlines(), added)

    path, at, call_text, reason = sites[0]
    suffix, proof = _format_site_proof(sites)
    title = (
        f"{change.name} changed its signature, but {path}:{at} still calls it as "
        f"`{call_text}`, which {reason}{suffix}"
    )

    return Finding(
        file=change.path,
        line=line,
        category="correctness",
        severity=Severity.HIGH,
        confidence=_CONFIDENCE,
        title=title,
        quoted_code=quoted,
        proof=proof,
    )


# ------------------------------------------------------------ deleted symbols


def _top_level_function_names(root: _AstNode, lang: str) -> list[tuple[str, _AstNode]]:
    """Return `(name, decl_node)` for top-level functions in `root`."""
    results: list[tuple[str, _AstNode]] = []
    if lang == "python":
        for node in _walk(root):
            if node.type == "function_definition" and _is_py_top_level(node):
                name = _text(node.child_by_field_name("name"))
                if name and not name.startswith("__"):
                    results.append((name, node))
    elif lang in _TS_JS_LANGS:
        for node in _walk(root):
            if node.type == "function_declaration" and _ts_is_module_level(node):
                name = _text(node.child_by_field_name("name"))
                if name:
                    results.append((name, node))
            elif (
                node.type == "variable_declarator"
                and node.parent is not None
                and node.parent.type == "lexical_declaration"
                and _ts_is_module_level(node.parent)
            ):
                val = node.child_by_field_name("value")
                if val is not None and val.type == "arrow_function":
                    name = _text(node.child_by_field_name("name"))
                    if name:
                        results.append((name, node.parent))
    elif lang == "go":
        for node in _walk(root):
            if node.type == "function_declaration":
                name = _text(node.child_by_field_name("name"))
                if name:
                    results.append((name, node))
    return results


def _has_any_definition(root: _AstNode | None, name: str, lang: str) -> bool:
    if root is None:
        return False
    if lang == "python":
        return bool(_function_defs(root, name))
    if lang in _TS_JS_LANGS:
        return bool(_ts_function_defs(root, name))
    if lang == "go":
        return bool(_go_function_defs(root, name))
    return False


def _deleted_anchor(filediff: FileDiff, decl_node: _AstNode, base_lines: list[str]) -> tuple[int, str]:
    """Choose a diff-valid line in `filediff` and quote the deleted function's header."""
    quoted = base_lines[decl_node.start_row].strip()
    if filediff.is_deleted or not filediff.hunks:
        return 1, quoted

    fn_lines = set(range(decl_node.start_row + 1, decl_node.end_row + 2))
    hunk = next(
        (h for h in filediff.hunks if fn_lines.intersection(h.deleted_lines)),
        filediff.hunks[0],
    )
    if hunk.added_lines:
        return hunk.added_lines[0], quoted
    if hunk.new_start >= 1 and hunk.new_count > 0:
        return hunk.new_start, quoted
    return 1, quoted


def prove_deleted_symbols(
    repo_root: Path | str,
    diffmap: DiffMap,
    head_sources: dict[str, str],
    base_sources: dict[str, str],
) -> list[Finding]:
    """Prove findings for deleted top-level functions that still have live callers.

    Never raises: any parse or search failure skips that symbol gracefully.
    """
    root = Path(repo_root)
    findings: list[Finding] = []

    for path, filediff in diffmap.items():
        if not (filediff.deleted or filediff.is_deleted):
            continue
        base_src = base_sources.get(path)
        if not base_src:
            continue
        lang = _language_for_path(path)
        if lang is None:
            continue

        base_root = _parse(base_src, lang)
        if base_root is None:
            continue

        head_src = head_sources.get(path, "")
        head_root = _parse(head_src, lang) if head_src else None
        base_pkg = _go_package_name(base_root) if lang == "go" else None
        base_lines = base_src.splitlines()

        for name, decl_node in _top_level_function_names(base_root, lang):
            if not filediff.is_deleted:
                fn_span = range(decl_node.start_row + 1, decl_node.end_row + 2)
                if not any(ln in filediff.deleted for ln in fn_span):
                    continue
            if _has_any_definition(head_root, name, lang):
                continue

            try:
                if count_definitions(root, name) != 0:
                    continue
            except Exception as exc:
                logger.warning("deleted_proof_def_search_failed file=%s name=%s error=%s", path, name, exc)
                continue

            trees: dict[str, _AstNode | None] = {}
            if head_root is not None:
                trees[path] = head_root

            sites: list[tuple[str, int, str]] = []
            seen: set[tuple[str, int]] = set()
            for hit in find_callers(root, name, from_path=path, limit=_CALLERS_TO_CHECK):
                if hit.path == path and (filediff.is_deleted or not head_src):
                    continue
                caller_lang = _language_for_path(hit.path)
                if not _same_language_family(lang, caller_lang):
                    continue
                assert caller_lang is not None
                caller_root = _load_caller_tree(root, hit.path, caller_lang, trees, head_sources)
                if caller_root is None:
                    continue

                calls = _verified_calls_for_hit(
                    root, path, lang, name, hit.path, hit.line, caller_root, False, base_pkg
                )
                for call in calls:
                    key = (hit.path, call.start_byte)
                    if key in seen:
                        continue
                    seen.add(key)
                    sites.append((hit.path, call.start_row + 1, _one_line(_text(call))))

            if not sites:
                continue

            line, quoted = _deleted_anchor(filediff, decl_node, base_lines)
            first_path, first_at, first_call = sites[0]
            more = len(sites) - 1
            title = f"{name} was deleted, but {first_path}:{first_at} still calls `{first_call}`"
            if more:
                title += f" (and {more} more call site{'s' if more != 1 else ''})"
            shown = "; ".join(f"{p}:{n} `{c}`" for p, n, c in sites[:_SITES_LISTED])
            proof = f"Checked by parsing, not by a model: {name} was removed, still called at {shown}"
            if len(sites) > _SITES_LISTED:
                proof += f"; and {len(sites) - _SITES_LISTED} more"

            findings.append(
                Finding(
                    file=path,
                    line=line,
                    category="correctness",
                    severity=Severity.HIGH,
                    confidence=_CONFIDENCE,
                    title=title,
                    quoted_code=quoted,
                    proof=proof,
                )
            )

    return findings

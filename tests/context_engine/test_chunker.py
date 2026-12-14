from groundtruth_review.context_engine.chunker import (
    enclosing_chunks,
    find_by_name,
    parse_file,
    parse_type_chunks,
)

PY_SRC = """class Bar:
    def method(self, x):
        return x * 2

def foo(a, b):
    result = Bar().method(a)
    return result + b

def caller_of_foo():
    return foo(1, 2)
"""


def test_parses_top_level_functions_and_methods():
    chunks = parse_file(PY_SRC, "sample.py")
    names = {c.name for c in chunks}
    assert names == {"method", "foo", "caller_of_foo"}


def test_line_ranges_are_one_indexed_inclusive():
    chunks = parse_file(PY_SRC, "sample.py")
    foo = find_by_name(chunks, "foo")
    assert foo is not None
    assert foo.start_line == 5  # "def foo(a, b):"
    assert foo.end_line == 7  # "    return result + b"


def test_enclosing_chunk_picks_the_innermost():
    chunks = parse_file(PY_SRC, "sample.py")
    # line 2 is inside Bar.method, not just "inside Bar"
    enclosing = enclosing_chunks(chunks, {2})
    assert [c.name for c in enclosing] == ["method"]


def test_enclosing_chunk_for_multiple_lines_across_functions():
    chunks = parse_file(PY_SRC, "sample.py")
    enclosing = enclosing_chunks(chunks, {2, 6})
    assert {c.name for c in enclosing} == {"method", "foo"}


def test_header_is_the_signature_line():
    chunks = parse_file(PY_SRC, "sample.py")
    foo = find_by_name(chunks, "foo")
    assert foo.header == "def foo(a, b):"


def test_javascript_also_works():
    js_src = "function foo(a, b) {\n  return a + b;\n}\n"
    chunks = parse_file(js_src, "sample.js")
    assert [c.name for c in chunks] == ["foo"]


def test_unknown_extension_degrades_to_empty_not_crash():
    assert parse_file("whatever content", "sample.xyz123") == []


def test_unparseable_source_degrades_gracefully():
    # Garbage Python — tree-sitter still produces a (possibly broken) parse
    # tree rather than raising, and worst case we just get fewer/no chunks.
    result = parse_file("def (((( not valid python at all", "broken.py")
    assert isinstance(result, list)


def test_parse_type_chunks_extracts_classes_interfaces_and_structs():
    py_types = parse_type_chunks(PY_SRC, "sample.py")
    assert [(c.name, c.start_line, c.end_line) for c in py_types] == [("Bar", 1, 3)]

    ts_src = (
        "export interface RateConfig {\n  rate: number;\n}\n"
        "export type Mode = 'fast' | 'slow';\n"
        "export class Runner {\n  run() {}\n}\n"
    )
    ts_types = parse_type_chunks(ts_src, "types.ts")
    assert {c.name for c in ts_types} == {"RateConfig", "Mode", "Runner"}

    go_src = (
        "package cfg\n"
        "type Config struct {\n\tTimeout int\n}\n"
        "type Handler interface {\n\tHandle() error\n}\n"
    )
    go_types = parse_type_chunks(go_src, "cfg.go")
    assert {c.name for c in go_types} == {"Config", "Handler"}


def test_ts_arrow_function_chunk_keeps_variable_name():
    ts_src = "export const computeRate = (price: number): number => {\n  return price * 2;\n};\n"
    chunks = parse_file(ts_src, "rate.ts")
    assert len(chunks) == 1
    assert chunks[0].name == "computeRate"

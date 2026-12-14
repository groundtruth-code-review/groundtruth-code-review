from groundtruth_review.context_engine import DEFAULT_EXCLUDE_PATTERNS, filter_diffmap
from groundtruth_review.context_engine.diffmap import parse_diff, render_file_diff

SIMPLE_DIFF = """diff --git a/app.py b/app.py
index 0000000..1111111 100644
--- a/app.py
+++ b/app.py
@@ -10,3 +10,4 @@ def handler():
 def handler():
     x = 1
-    return x
+    return x + 1
+    # trailing comment
"""


def test_parses_file_path():
    dm = parse_diff(SIMPLE_DIFF)
    assert "app.py" in dm


def test_tracks_added_line_numbers():
    dm = parse_diff(SIMPLE_DIFF)
    # context line 10 ("def handler():"), context line 11 ("x = 1"),
    # then one removed + two added starting at new-file line 12.
    assert dm["app.py"].added == {12, 13}


def test_hunk_metadata():
    dm = parse_diff(SIMPLE_DIFF)
    hunks = dm["app.py"].hunks
    assert len(hunks) == 1
    h = hunks[0]
    assert h.old_start == 10 and h.new_start == 10
    assert h.removed_count == 1


def test_multiple_files_in_one_diff():
    text = SIMPLE_DIFF + (
        "diff --git a/other.py b/other.py\n"
        "index 0000000..2222222 100644\n"
        "--- a/other.py\n"
        "+++ b/other.py\n"
        "@@ -1,1 +1,2 @@\n"
        " first line\n"
        "+second line\n"
    )
    dm = parse_diff(text)
    assert set(dm.keys()) == {"app.py", "other.py"}
    assert dm["other.py"].added == {2}


def test_pure_deletion_is_tracked_with_deleted_lines():
    text = (
        "diff --git a/gone.py b/gone.py\n"
        "deleted file mode 100644\n"
        "index 1111111..0000000\n"
        "--- a/gone.py\n"
        "+++ /dev/null\n"
        "@@ -1,2 +0,0 @@\n"
        "-line one\n"
        "-line two\n"
    )
    dm = parse_diff(text)
    assert set(dm.keys()) == {"gone.py"}
    fd = dm["gone.py"]
    assert fd.is_deleted is True
    assert fd.added == set()
    assert fd.deleted == {1, 2}
    assert fd.hunks[0].deleted_lines == (1, 2)
    rendered = render_file_diff("gone.py", fd)
    assert "--- a/gone.py" in rendered
    assert "+++ /dev/null" in rendered


def test_dev_null_on_both_sides_does_not_crash():
    text = "--- /dev/null\n+++ /dev/null\n@@ -0,0 +0,0 @@\n"
    assert parse_diff(text) == {}


def test_tracks_deleted_line_numbers_in_mixed_diff():
    dm = parse_diff(SIMPLE_DIFF)
    # context 10, context 11, then line 12 removed
    assert dm["app.py"].deleted == {12}
    assert dm["app.py"].hunks[0].deleted_lines == (12,)


def test_new_file_sets_is_new_flag():
    text = (
        "diff --git a/fresh.py b/fresh.py\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        "+++ b/fresh.py\n"
        "@@ -0,0 +1,2 @@\n"
        "+x = 1\n"
        "+y = 2\n"
    )
    dm = parse_diff(text)
    assert dm["fresh.py"].is_new is True
    assert dm["fresh.py"].added == {1, 2}
    assert dm["fresh.py"].deleted == set()
    assert "--- /dev/null" in render_file_diff("fresh.py", dm["fresh.py"])


def test_filter_diffmap_defaults_exclude_lockfiles_generated_and_vendor():
    paths = [
        "src/app.py",
        "package-lock.json",
        "frontend/yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "Pipfile.lock",
        "Cargo.lock",
        "go.sum",
        "composer.lock",
        "Gemfile.lock",
        "static/app.min.js",
        "static/app.min.css",
        "static/app.js.map",
        "api/service.pb.go",
        "api/service_pb2.py",
        "src/schema.generated.ts",
        "lib/model.g.dart",
        "tests/__snapshots__/ui.snap",
        "vendor/pkg/dep.go",
        "node_modules/left-pad/index.js",
        "frontend/node_modules/pkg/index.js",
        "dist/bundle.js",
        "build/output.py",
        "tests/test_app.py",
    ]
    diff_text = "".join(
        f"diff --git a/{p} b/{p}\n--- a/{p}\n+++ b/{p}\n@@ -1,1 +1,1 @@\n-old\n+new\n"
        for p in paths
    )
    dm = parse_diff(diff_text)
    kept, skipped = filter_diffmap(dm)
    assert list(kept.keys()) == ["src/app.py", "tests/test_app.py"]
    assert len(skipped) == len(paths) - 2
    assert "package-lock.json" in DEFAULT_EXCLUDE_PATTERNS
    assert "vendor/**" in DEFAULT_EXCLUDE_PATTERNS


def test_filter_diffmap_custom_globs_and_include_defaults_false():
    diff_text = "".join(
        f"diff --git a/{p} b/{p}\n--- a/{p}\n+++ b/{p}\n@@ -1,1 +1,1 @@\n-old\n+new\n"
        for p in ["package-lock.json", "docs/guide.md", "docs/api/ref.md", "src/main.py"]
    )
    dm = parse_diff(diff_text)

    kept, skipped = filter_diffmap(dm, exclude_patterns=["docs/**/*.md"], include_defaults=False)
    assert list(kept.keys()) == ["package-lock.json", "src/main.py"]
    assert skipped == ["docs/guide.md", "docs/api/ref.md"]

    kept2, skipped2 = filter_diffmap(dm, exclude_patterns=["docs/**"])
    assert list(kept2.keys()) == ["src/main.py"]
    assert skipped2 == ["package-lock.json", "docs/guide.md", "docs/api/ref.md"]


def test_garbage_input_never_raises():
    assert parse_diff("this is not a diff at all\njust some text") == {}
    assert parse_diff("") == {}


def test_render_file_diff_reconstructs_the_hunk_body():
    dm = parse_diff(SIMPLE_DIFF)
    rendered = render_file_diff("app.py", dm["app.py"])
    assert "--- a/app.py" in rendered
    assert "+++ b/app.py" in rendered
    assert "+    return x + 1" in rendered
    assert "-    return x" in rendered


def test_render_file_diff_isolates_one_file_from_a_multi_file_diff():
    text = SIMPLE_DIFF + (
        "diff --git a/other.py b/other.py\n"
        "index 0000000..2222222 100644\n"
        "--- a/other.py\n"
        "+++ b/other.py\n"
        "@@ -1,1 +1,2 @@\n"
        " first line\n"
        "+totally unrelated addition\n"
    )
    dm = parse_diff(text)
    rendered = render_file_diff("app.py", dm["app.py"])
    assert "totally unrelated addition" not in rendered
    assert "+++ b/other.py" not in rendered

import subprocess

import pytest

from groundtruth_review.git_source import (
    GitError,
    git_diff,
    git_diff_range,
    is_ancestor,
    load_sources,
    merge_base,
    show_file,
)


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")

    (tmp_path / "invoice.py").write_text("def calculate_discount(price):\n    return price * 0.9\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "base")
    base_sha = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()

    (tmp_path / "invoice.py").write_text(
        "def calculate_discount(price, promos):\n"
        "    rate = sum(p.rate for p in promos)\n"
        "    return price * rate\n"
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "head")

    return tmp_path, base_sha


def test_git_diff_shows_the_actual_change(repo):
    repo_path, base_sha = repo
    diff = git_diff(repo_path, base_sha, "HEAD")
    assert "calculate_discount" in diff
    assert "+    rate = sum(p.rate for p in promos)" in diff


def test_show_file_at_a_ref(repo):
    repo_path, base_sha = repo
    content = show_file(repo_path, base_sha, "invoice.py")
    assert content == "def calculate_discount(price):\n    return price * 0.9\n"


def test_show_file_missing_at_ref_returns_none_not_raise(repo):
    repo_path, base_sha = repo
    assert show_file(repo_path, base_sha, "does_not_exist.py") is None


def test_load_sources_skips_missing_paths(repo):
    repo_path, base_sha = repo
    sources = load_sources(repo_path, base_sha, ["invoice.py", "nope.py"])
    assert set(sources.keys()) == {"invoice.py"}


def test_load_sources_at_head(repo):
    repo_path, base_sha = repo
    sources = load_sources(repo_path, "HEAD", ["invoice.py"])
    assert "promos" in sources["invoice.py"]


def test_merge_base_is_the_common_ancestor(repo):
    repo_path, base_sha = repo
    assert merge_base(repo_path, base_sha, "HEAD") == base_sha


def test_git_diff_raises_gitError_on_bad_refs(repo):
    repo_path, _ = repo
    with pytest.raises(GitError):
        git_diff(repo_path, "not-a-real-ref", "also-not-real")


def test_is_ancestor_true_for_ancestor_and_false_for_diverged_or_missing(repo):
    repo_path, base_sha = repo
    head_sha = subprocess.run(
        ["git", "-C", str(repo_path), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()

    assert is_ancestor(repo_path, base_sha, head_sha) is True
    assert is_ancestor(repo_path, head_sha, head_sha) is True
    assert is_ancestor(repo_path, head_sha, base_sha) is False
    assert is_ancestor(repo_path, "0" * 40, head_sha) is False

    # Simulate a rebased/diverged branch from base_sha
    _git(repo_path, "checkout", "-q", "-b", "rebased", base_sha)
    (repo_path / "invoice.py").write_text("def calculate_discount(price):\n    return price * 0.8\n")
    _git(repo_path, "add", ".")
    _git(repo_path, "commit", "-q", "-m", "rebased commit")

    assert is_ancestor(repo_path, head_sha, "HEAD") is False


def test_git_diff_range_shows_two_dot_diff_and_raises_on_bad_refs(repo):
    repo_path, base_sha = repo
    (repo_path / "invoice.py").write_text(
        "def calculate_discount(price, promos):\n"
        "    rate = sum(p.rate for p in promos)\n"
        "    return max(0.0, price * rate)\n"
    )
    _git(repo_path, "add", ".")
    _git(repo_path, "commit", "-q", "-m", "second commit")
    prev_sha = subprocess.run(
        ["git", "-C", str(repo_path), "rev-parse", "HEAD~1"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()

    inc_diff = git_diff_range(repo_path, prev_sha, "HEAD")
    assert "+    return max(0.0, price * rate)" in inc_diff
    assert "rate = sum(p.rate for p in promos)" in inc_diff
    # The earlier commit's change from base_sha -> prev_sha is not an added line in prev_sha..HEAD
    assert "+    rate = sum(p.rate for p in promos)" not in inc_diff

    with pytest.raises(GitError):
        git_diff_range(repo_path, "missing-ref", "HEAD")

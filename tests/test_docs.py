"""Regression checks for the generated, dependency-free documentation site."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


class Document(HTMLParser):
    """Collect document ids, links, and a few semantic structure markers."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.references: list[str] = []
        self.h1_count = 0
        self.main_count = 0
        self.lang: str | None = None
        self.canonical = ""
        self.open_graph: dict[str, str] = {}
        self.title_text = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "html":
            self.lang = attributes.get("lang")
        if tag == "link" and attributes.get("rel") == "canonical":
            self.canonical = attributes.get("href") or ""
        if tag == "meta" and (key := attributes.get("property")) and key.startswith("og:"):
            self.open_graph[key] = attributes.get("content") or ""
        if tag == "title":
            self._in_title = True
        if tag == "h1":
            self.h1_count += 1
        if tag == "main":
            self.main_count += 1
        if "id" in attributes and attributes["id"]:
            self.ids.append(attributes["id"] or "")
        for key in ("href", "src", "xlink:href", "poster", "data", "data-index", "data-animation"):
            value = attributes.get(key)
            if value:
                self.references.append(value)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_text += data


def read_documents(root: Path) -> dict[Path, Document]:
    result = {}
    for path in sorted(root.rglob("*.html")):
        parser = Document()
        parser.feed(path.read_text(encoding="utf-8"))
        parser.close()
        result[path.resolve()] = parser
    return result


@pytest.fixture(scope="module")
def generated_docs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Run the checked-in generator from an isolated temporary docs tree."""
    temp_docs = tmp_path_factory.mktemp("generated-docs") / "docs"
    (temp_docs / "assets").mkdir(parents=True)
    for name in ("build_guide.py", "home.html.in", "build_flow_svg.py", "assets/site.css", "assets/docs.js"):
        shutil.copy2(DOCS / name, temp_docs / name)
    shutil.copy2(DOCS / "assets/model-catalog.js", temp_docs / "assets")
    for script in ("build_guide.py", "build_flow_svg.py"):
        subprocess.run([sys.executable, str(temp_docs / script)], check=True, cwd=ROOT)
    return temp_docs


def test_generated_pages_and_search_index_are_in_sync(generated_docs: Path) -> None:
    """Generated artifacts committed in docs/ must match a fresh generation."""
    generated_files = [
        *generated_docs.rglob("*.html"),
        generated_docs / "assets/search-index.js",
        generated_docs / "assets/review-flow.svg",
    ]
    for generated in generated_files:
        checked_in = DOCS / generated.relative_to(generated_docs)
        assert checked_in.is_file(), f"generated artifact is missing: {checked_in.relative_to(ROOT)}"
        assert checked_in.read_bytes() == generated.read_bytes(), (
            f"{checked_in.relative_to(ROOT)} is stale; run python3 docs/build_guide.py"
        )


def test_site_has_semantic_page_structure() -> None:
    documents = read_documents(DOCS)
    assert DOCS / "index.html" in {Path(p) for p in documents}, "missing docs/index.html"
    guide_pages = list((DOCS / "guide").glob("*.html"))
    assert guide_pages, "the generated guide has no pages"

    for path in [DOCS / "index.html", *guide_pages]:
        parser = documents[path.resolve()]
        relative = path.relative_to(ROOT)
        assert parser.lang, f"{relative} must declare its document language"
        assert parser.title_text.strip(), f"{relative} must have a nonempty title"
        assert parser.h1_count == 1, f"{relative} should have one page heading, found {parser.h1_count}"
        assert parser.main_count == 1, f"{relative} should have one main content landmark"


def test_public_links_and_share_card() -> None:
    site = "https://groundtruth-code-review.github.io/groundtruth-code-review/"
    for path, page in read_documents(DOCS).items():
        relative = path.relative_to(DOCS).as_posix()
        assert page.canonical == site + ("" if relative == "index.html" else relative)
        assert page.open_graph["og:url"] == page.canonical
        assert page.open_graph["og:title"] == page.title_text
        assert page.open_graph["og:image:alt"]
        assert page.open_graph["og:image"] == site + "assets/groundtruth-card.png"
        assert page.open_graph["og:image:width"] == "1200"
        assert page.open_graph["og:image:height"] == "630"

    # The PNG header holds the image dimensions in big-endian order.
    card = (DOCS / "assets/groundtruth-card.png").read_bytes()
    assert card.startswith(b"\x89PNG\r\n\x1a\n")
    assert int.from_bytes(card[16:20], "big") == 1200
    assert int.from_bytes(card[20:24], "big") == 630


def test_each_page_references_matching_asset_versions() -> None:
    pages = read_documents(DOCS)
    for name in ("site.css", "docs.js", "search-index.js"):
        digest = hashlib.sha256((DOCS / "assets" / name).read_bytes()).hexdigest()[:12]
        for path, page in pages.items():
            assert any(ref.endswith(f"assets/{name}?v={digest}") for ref in page.references), (
                f"{path.relative_to(ROOT)} needs the current version of {name}"
            )


def test_html_ids_are_unique() -> None:
    duplicates = []
    for path, parser in read_documents(DOCS).items():
        for identifier, count in Counter(parser.ids).items():
            if count > 1:
                duplicates.append(f"{path.relative_to(ROOT)}: #{identifier} ({count} times)")
    assert not duplicates, "Duplicate HTML ids:\n" + "\n".join(duplicates)


def test_local_html_references_resolve_including_fragments() -> None:
    documents = read_documents(DOCS)
    ids_by_path = {path: set(parser.ids) for path, parser in documents.items()}
    errors = []

    for source, parser in documents.items():
        for reference in parser.references:
            parts = urlsplit(reference)
            if parts.scheme or parts.netloc:
                continue
            raw_path = unquote(parts.path)
            target = (DOCS / raw_path.lstrip("/")) if raw_path.startswith("/") else (source.parent / raw_path)
            target = target.resolve()
            if not raw_path:
                target = source
            if not target.is_file():
                errors.append(f"{source.relative_to(ROOT)} -> {reference} (missing {target})")
                continue
            if parts.fragment:
                target_ids = ids_by_path.get(target)
                if target_ids is None:
                    target_parser = Document()
                    try:
                        target_parser.feed(target.read_text(encoding="utf-8"))
                    except (UnicodeDecodeError, OSError):
                        continue
                    target_ids = set(target_parser.ids)
                    ids_by_path[target] = target_ids
                fragment = unquote(parts.fragment)
                if fragment not in target_ids:
                    errors.append(f"{source.relative_to(ROOT)} -> {reference} (missing #{fragment})")

    assert not errors, "Broken local HTML references:\n" + "\n".join(errors)


def test_search_index_entries_point_to_real_content() -> None:
    index_path = DOCS / "assets" / "search-index.js"
    try:
        source = index_path.read_text(encoding="utf-8").strip()
        prefix = "window.GROUNDTRUTH_SEARCH_INDEX = "
        suffix = ";"
        if not source.startswith(prefix) or not source.endswith(suffix):
            raise ValueError("expected window.GROUNDTRUTH_SEARCH_INDEX assignment")
        entries = json.loads(source[len(prefix) : -len(suffix)])
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        pytest.fail(f"search index is missing or invalid JSON: {exc}")
    assert isinstance(entries, list) and entries, "search index must be a nonempty array"

    destinations = {entry["title"]: entry["url"] for entry in entries if isinstance(entry, dict)}
    assert destinations["--dry-run"].endswith("#flag-dry-run")
    assert destinations["min_confidence"].endswith("#setting-min_confidence")
    documents = read_documents(DOCS)
    errors = []
    required_fields = {"title", "section", "url", "group", "snippet"}
    for offset, entry in enumerate(entries):
        if not isinstance(entry, dict) or not required_fields <= entry.keys():
            errors.append(f"entry {offset} lacks one of {sorted(required_fields)}")
            continue
        if any(not isinstance(entry[field], str) or not entry[field].strip() for field in required_fields):
            errors.append(f"entry {offset} has an empty or non-string search field")
            continue
        parts = urlsplit(entry["url"])
        if parts.scheme or parts.netloc:
            errors.append(f"entry {offset} has a non-local URL: {entry['url']}")
            continue
        target = (DOCS / unquote(parts.path)).resolve()
        if not target.is_file():
            errors.append(f"entry {offset} points to missing page: {entry['url']}")
        elif parts.fragment:
            target_ids = documents.get(target)
            if target_ids is None:
                parser = Document()
                parser.feed(target.read_text(encoding="utf-8"))
                documents[target] = parser
                target_ids = parser
            if unquote(parts.fragment) not in target_ids.ids:
                errors.append(f"entry {offset} points to missing fragment: {entry['url']}")

    assert not errors, "Invalid search index entries:\n" + "\n".join(errors)


def test_builder_catalog_is_versioned_and_routable() -> None:
    from groundtruth_review.config import load_config_text

    asset = DOCS / "assets/model-catalog.js"
    digest = hashlib.sha256(asset.read_bytes()).hexdigest()[:12]
    for path, page in read_documents(DOCS).items():
        loaded = any(ref.endswith(f"assets/{asset.name}?v={digest}") for ref in page.references)
        assert loaded == (path.name == "configuration.html")
    data = json.loads(asset.read_text().removeprefix("window.GROUNDTRUTH_MODELS = ").removesuffix(";\n"))
    assert set(data) == {"anthropic", "openai", "gemini", "groq", "nvidia_nim", "openrouter"}
    for route, models in data.items():
        assert models
        for model in models:
            model_id = json.dumps(f"{route}/{model['id']}")
            load_config_text(f"model: {model_id}\nverify_model: {model_id}")


def test_analysis_pagination_and_publication(monkeypatch, tmp_path) -> None:
    monkeypatch.syspath_prepend(str(DOCS))
    import model_catalog as catalog

    monkeypatch.setattr(catalog, "PROVIDERS", {"openrouter": "openrouter"})
    monkeypatch.setattr(catalog, "OUTPUT", tmp_path / "models.js")
    monkeypatch.setattr(sys, "argv", ["model_catalog.py"])
    monkeypatch.setenv("ARTIFICIAL_ANALYSIS_API_KEY", "test-only")
    monkeypatch.delenv("PUBLISH_ANALYSIS", raising=False)
    pages = []
    tier = "free"

    def fake_get(url, headers=None):
        if url == catalog.MODELS_URL:
            model = {
                "id": "vendor/model-1.2",
                "name": "Model",
                "modalities": {"input": ["text"], "output": ["text"]},
            }
            return {"openrouter": {"models": {"test": model}}}
        assert headers == {"x-api-key": "test-only"}
        page = int(url.split("=")[-1])
        pages.append(page)
        return {
            "tier": tier,
            "pagination": {"page": page, "has_more": page == 1},
            "data": [{"slug": "other" if page == 1 else "model-1-2"}],
        }

    monkeypatch.setattr(catalog, "get_json", fake_get)
    catalog.main()
    assert pages == [1, 2]
    public = catalog.OUTPUT.read_text()
    assert "vendor/model-1.2" in public and "analysis" not in public and "test-only" not in public
    monkeypatch.setenv("PUBLISH_ANALYSIS", "true")
    with pytest.raises(ValueError, match="commercial"):
        catalog.main()
    assert catalog.OUTPUT.read_text() == public
    tier = "commercial"
    catalog.main()
    assert '"analysis": "model-1-2"' in catalog.OUTPUT.read_text()

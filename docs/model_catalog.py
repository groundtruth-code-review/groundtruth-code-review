"""Refresh the public config builder's suggestions. No API keys enter the site."""

import argparse
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

OUTPUT = Path(__file__).parent / "assets" / "model-catalog.js"
MODELS_URL = "https://models.dev/api.json"
AA_URL = "https://artificialanalysis.ai/api/v2/language/models/free"
# Groundtruth routing prefix -> Models.dev provider. Azure deployments and
# local Ollama tags are chosen by the operator, not a public model registry.
PROVIDERS = {
    "anthropic": "anthropic",
    "openai": "openai",
    "gemini": "google",
    "groq": "groq",
    "nvidia_nim": "nvidia",
    "openrouter": "openrouter",
}


def get_json(url, headers=None):
    request = Request(url, headers={"User-Agent": "Groundtruth-Docs/1.0"})
    for name, value in (headers or {}).items():
        request.add_unredirected_header(name, value)
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def analysis_models(key, publish=False):
    """Read every page, or fail the refresh without publishing partial results."""
    page = 1
    while True:
        result = get_json(f"{AA_URL}?page={page}", {"x-api-key": key})
        if publish and result["tier"] != "commercial":
            raise ValueError("The public catalog requires a redistribution-enabled commercial key.")
        pagination = result["pagination"]
        if pagination["page"] != page or not result["data"]:
            raise ValueError("Incomplete Artificial Analysis page")
        yield from result["data"]
        if not pagination["has_more"]:
            return
        page += 1


def normalized(value):
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def catalog(providers, analysis):
    # AA evaluates models, not necessarily the identifiers accepted by each
    # endpoint. Match only unambiguous slugs. Always use the provider's ID.
    slugs = {}
    for row in analysis:
        slug = row["slug"]
        if not re.fullmatch(r"[a-z0-9.-]+", slug):
            continue
        slugs.setdefault(normalized(slug), set()).add(slug)

    result = {}
    for route, source in PROVIDERS.items():
        models = []
        for model in providers[source]["models"].values():
            model_id = model["id"]
            modes = model["modalities"]
            if "text" not in modes["input"] or "text" not in modes["output"]:
                continue
            if model.get("status") == "deprecated" or re.search(
                r"(?:^|[-/])(embedding|tts|image|whisper|guard|safeguard|safety|live|lyria|rerank|translate)(?:[-/]|$)",
                model_id,
            ):
                continue
            if not re.fullmatch(r"[a-zA-Z0-9._:/-]+", model_id):
                continue
            # Match the application's embedded credential guard.
            if re.search(r"\b(sk-[A-Za-z0-9_-]{10,}|[A-Za-z0-9_-]{32,})\b", model_id):
                continue
            entry = {"id": model_id, "name": model["name"]}
            matches = slugs.get(normalized(model_id.rsplit("/", 1)[-1]), set())
            if len(matches) == 1:
                entry["analysis"] = next(iter(matches))
            models.append(entry)
        if not models:
            raise ValueError(f"No usable models for {route}")
        result[route] = sorted(models, key=lambda m: ("analysis" not in m, m["id"]))
    if slugs and not any("analysis" in model for group in result.values() for model in group):
        raise ValueError("No Artificial Analysis models matched provider IDs")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--private", action="store_true", help="Build a private copy in a temporary directory"
    )
    args = parser.parse_args()
    key = os.environ.get("ARTIFICIAL_ANALYSIS_API_KEY")
    providers = get_json(MODELS_URL)
    publish = not args.private and os.environ.get("PUBLISH_ANALYSIS") == "true"
    if (publish or args.private) and not key:
        raise ValueError("Artificial Analysis matches require a key")
    data = catalog(providers, [])
    if key:
        try:
            matched = catalog(providers, analysis_models(key, publish))
        except (OSError, ValueError, KeyError, TypeError):
            if publish or args.private:
                raise
            print("::warning::Artificial Analysis coverage check failed. Using provider IDs only.")
        else:
            if publish or args.private:
                data = matched
            else:
                print("Artificial Analysis coverage check passed. Provider IDs only.")

    # Standalone JS works from file:// as well as on GitHub Pages.
    payload = json.dumps(data, indent=2, ensure_ascii=True)
    output = OUTPUT
    if args.private:
        root = Path(tempfile.mkdtemp(prefix="groundtruth-private-"))
        docs = OUTPUT.parent.parent
        for name in ("guide", "assets"):
            shutil.copytree(docs / name, root / name)
        shutil.copy2(docs / "index.html", root)
        output = root / "assets" / OUTPUT.name
        print(
            "Private builder:", (root / "guide/configuration.html").as_uri() + "#interactive-config-builder"
        )
    output.write_text("window.GROUNDTRUTH_MODELS = " + payload + ";\n", encoding="utf-8")
    print("Provider IDs:", sum(map(len, data.values())))


if __name__ == "__main__":
    main()

# Contributing

Thanks for looking at this. It's early but runnable: the pipeline, the CLI,
the eval harness and three platform adapters exist. The self-hosted server
mode for Bitbucket Data Center does not, so there's real room to shape that
one.

## Setup

```bash
git clone https://github.com/groundtruth-code-review/groundtruth-code-review
cd groundtruth-code-review
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest             # the package
pytest adapters    # the adapters, which import no package code
ruff check .       # all three green before you start, and before you open a PR
```

No API key needed to develop on `context_engine` or `quality_gate` — neither
makes a network call in its test suite (the skeptic pass is tested against a
fake LLM implementing the same narrow `complete_json` protocol the real
client uses).

## Editing the documentation

Edit the [homepage template](docs/home.html.in) for the overview and
[guide generator](docs/build_guide.py) for page content and shared navigation.
The [stylesheet](docs/assets/site.css) and [browser controls](docs/assets/docs.js)
are shared by every page. Regenerate from the repository root with Python 3.10+.

```bash
python3 docs/build_guide.py
python3 docs/build_flow_svg.py
pytest -q tests/test_docs.py
```

Open `docs/index.html` directly to check the site. Try a search for `--dry-run`,
follow the result, and check the mobile menu and both themes. Include the
regenerated HTML, search index and README diagram with your edits.

### Refreshing the config builder

The daily **Refresh builder models** workflow updates the checked-in catalog.
To refresh locally, run `python3 docs/model_catalog.py` before rebuilding the guide.
[Models.dev](https://models.dev/) supplies provider IDs under its
[MIT license](docs/assets/models-dev-LICENSE.txt). Suggestions are optional.
Azure deployment names, Ollama tags and custom endpoints use manual entry.

Set `ARTIFICIAL_ANALYSIS_API_KEY` in the environment or Actions secrets for
a coverage check against the [Artificial Analysis API](https://artificialanalysis.ai/data-api).
Run `python3 docs/model_catalog.py --private` to generate a temporary local copy
with matching models listed first and linked to their benchmarks. Keep this
copy private. Only enable the Actions variable `PUBLISH_ANALYSIS=true` with
a commercial license covering public redistribution. A failed licensed refresh
leaves the previous catalog intact.

## Ground rules, carried forward on purpose

A few of these came from real failures in the internal system this project
is modeled on, not from taste — breaking them tends to reintroduce a bug
that already happened once:

- **A finding's identity never includes anything a model wrote** — only
  what it points at (file, changed-code content, category). See
  `quality_gate/fingerprint.py`'s docstring for why; there's a regression
  test (`test_two_distinct_findings_in_the_same_hunk_do_not_collapse`) that
  should never go red.
- **Skeptic confidence multiplies, never averages.** If a change makes
  `test_multiply_not_average_a_confident_wrong_answer_cannot_win` fail,
  that's the change to reconsider, not the test.
- **Nothing in `context_engine` or `quality_gate` imports anything
  platform-specific** (no GitHub/GitLab/Bitbucket API calls, no SCM-shaped
  data types). That boundary is what makes "any platform" true later —
  keep platform logic in `adapters/` once it exists.
- **A missing language grammar, an unparseable file, or a failed search
  degrades the review — it never crashes it.** Functions in `context_engine`
  return empty results on failure, not exceptions, on purpose. Match that
  pattern in new code.
- **Secrets are environment variables. Full stop.** Never add a code path
  that reads a key from a config file or accepts one as a plain CLI
  argument that'd show up in shell history.
- **The summary may only regroup findings that already passed the gate.** It
  is the one piece of text on a pull request the gate never checked itself,
  so `summary.py` throws away any summary naming a file outside the verified
  set and falls back to the plain list. Never relax that check to make the
  wording nicer.
- **Adapters import `common`, never `groundtruth`.** Each adapter owns its
  API calls and nothing else; shared wording lives in `adapters/common.py`.
  An adapter that imports the package would stop being installable with
  nothing but a Python interpreter.
- **A new gate stage records why it dropped a finding.** `DropStage` is what
  the eval harness grades against; a silent drop is invisible to it.

## What's most useful to work on right now

Two pieces are open: publishing to PyPI, and `adapters/bitbucket_dc` with the
Helm chart that installs it (scoped in
[docs/server-mode-design.md](docs/server-mode-design.md)). The honest version
of the second needs real repositories to profile: the claim that module makes is a deployment sized from measurement,
not a Helm chart full of guessed numbers.

Adding a case to `cases/` is the smallest useful contribution, and often the
most valuable: every case is a bug the tool can never silently stop
catching.

## Pull requests

Small and focused beats large and sweeping. Add or update tests for
anything behavioral — this project measures itself (see "Measuring it"
in the README), so untested behavior is the thing most
likely to regress silently.

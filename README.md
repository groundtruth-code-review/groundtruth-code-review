# groundtruth-review

**An AI code reviewer that proves what it claims.**

[![ci](https://github.com/groundtruth-code-review/groundtruth-code-review/actions/workflows/ci.yml/badge.svg)](https://github.com/groundtruth-code-review/groundtruth-code-review/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Groundtruth checks each finding against your code before it posts a pull
request comment. A second model call challenges AI findings. Parser proofs
and imported SARIF results skip that call. Git, Tree-sitter and caller search
supply context without a vector database.

Bring your own model and your own API key — Anthropic, OpenAI, Azure, NVIDIA
NIM, Groq, OpenRouter, Gemini, a fully local Ollama model, or any
OpenAI-compatible endpoint, picked by one config line. Runs anywhere your
code already lives: GitHub, GitLab, Bitbucket Cloud, or self-hosted Bitbucket
Data Center.

> **Status: early / alpha.** The pipeline, the CLI, the eval harness and the
> GitHub, GitLab and Bitbucket Cloud adapters are implemented and tested
> with offline fixtures, adapter tests, and labeled evaluation cases.
> An optional server mode —
> an ingest API, the database behind it, feedback capture, a stats endpoint,
> and read-only tuning recommendations (`GET /recommendations`) — is implemented
> too; a webhook receiver for Bitbucket Data Center and anything that applies
> feedback automatically are not; see
> [docs/server-mode-design.md](docs/server-mode-design.md). Nothing here is
> published to PyPI yet (trusted publishing is wired in
> `.github/workflows/release.yml`) — the install instructions below use a git
> URL for the current source.

The [getting started guide](https://groundtruth-code-review.github.io/groundtruth-code-review/guide/getting-started.html)
walks through a local dry run without an API key. Then use the [integration guides](https://groundtruth-code-review.github.io/groundtruth-code-review/guide/integrations.html)
for [GitHub Actions](https://groundtruth-code-review.github.io/groundtruth-code-review/guide/integrations.html#github-actions-and-github-enterprise-server),
[GitLab CI](https://groundtruth-code-review.github.io/groundtruth-code-review/guide/integrations.html#gitlab-ci),
[Bitbucket Cloud](https://groundtruth-code-review.github.io/groundtruth-code-review/guide/integrations.html#bitbucket-cloud), or
[container CI](https://groundtruth-code-review.github.io/groundtruth-code-review/guide/integrations.html#kubernetes-tekton-argo-jenkins-air-gapped-container).
Continue with [configuration](https://groundtruth-code-review.github.io/groundtruth-code-review/guide/configuration.html),
[security](https://groundtruth-code-review.github.io/groundtruth-code-review/guide/security.html), and
[troubleshooting](https://groundtruth-code-review.github.io/groundtruth-code-review/guide/troubleshooting.html).

## How a review flows

Seven stages, each handing the next exactly one thing. Only three call a
model, and each is a round trip: stage 4 sends one file's diff with the
assembled context and gets candidate findings back, stage 5 sends a single
finding with its evidence and gets a verdict, stage 6 sends the verified set
and gets one grouped summary. Everything else — parsing, searching, quote
matching, fingerprinting — is ordinary code.

![Animated diagram of the seven stages: Trigger, Collect, Build context, Propose, Verify, Summarize, Publish. Packets travel between stages, arrows go out to a model and back at stages 4, 5 and 6, and findings that fail the gate are dropped at stage 5 with a reason.](docs/assets/review-flow.svg)

The same pipeline, with a worked example traced through every stage, is at
**[groundtruth-code-review.github.io/groundtruth-code-review](https://groundtruth-code-review.github.io/groundtruth-code-review/)**.

Stage 3 is where the interesting work happens, and it calls no model at all:
a changed line becomes the whole function that contains it, that function's
real callers are found by text search (and their callers, one step further),
the definitions of functions the new lines call are added, and a changed
signature promotes the direct callers to must-include &mdash; which is how a
break in a file the pull request never touched still reaches the reviewer.

## Why

Most AI PR reviewers optimize for *coverage* — say something about everything.
This one optimizes for *precision* — a quiet, accurate bot beats a chatty,
clever one, because a wrong comment costs more trust than a missed one. Two
decisions follow from that:

1. **Context is deterministic, not retrieved.** Instead of embeddings and
   similarity search, the reviewer parses the actual changed function, finds
   its real callers (and what the new code calls) with a text search, and — if
   a function's signature changed — promotes those callers to *must-include*
   context. A caller still
   passing the old argument list is exactly the bug a diff-only review can't
   see.
2. **Nothing posts unverified.** Each model finding must quote real code, get
   cross-examined by a second
   LLM call whose confidence is *multiplied* against the first — never
   averaged, because averaging lets a confident wrong answer outvote a
   skeptical right one — and clear a fingerprint check so re-runs never
   duplicate a comment or falsely mark a live bug resolved.

## How the design differs from other tools

Compared on two questions, from how Qodo, CodeRabbit and Open Code Review
describe themselves. This maps design choices; it is not a benchmark, and we
have not run any of them against Groundtruth.

| | What decides the code the model reads | What checks a claim before it posts |
| --- | --- | --- |
| **Groundtruth** | Code. Tree-sitter finds the changed function and a text search finds its callers and what the new code calls. The same diff gives the same context. | The quote must exist in the diff, on a changed line. A second model, optionally from another provider, can veto it, except for a break the parser proves, which skips it. Every drop is recorded with a reason. |
| Open Code Review¹ | Rules pick the files, then an agent reads files and searches the codebase. | Separate modules for comment position and content. The README doesn't detail filtering. |
| CodeRabbit | A map of definitions and references plus an embedding index, then shell commands from the review agent. | Runs shell and Python checks in an isolated environment to confirm an assumption. |
| Qodo | The agent fetches context itself with git diff, grep and file reads. Its codebase index was removed in 2.4. | Not described in the sources we read. |

**Where they are ahead of us:**

- **They can keep digging.** We follow callers two steps out (three at most)
  and add the definitions of what the new lines call, by fixed rules. A bug
  further out, or in a file type outside the 18 we search, is out of reach. The
  other three give an agent tools to grep and read as far as it decides to.
- **Their checks run; ours mostly read.** CodeRabbit executes commands and
  linters and attaches what came back. We run nothing from the PR itself,
  since a pull request's own tooling would run inside your CI. Instead, we
  prove signature breaks by parsing (Python, TypeScript/JavaScript, and Go
  callers tested against changed parameters, plus deleted symbols still called
  elsewhere) and optionally ingest SARIF 2.1.0 reports from external linters
  via `--sarif` (`ruff`, `mypy`, `tsc`, `semgrep`, `golangci-lint`, etc.) into
  the same grounding and dedupe checks. Every other claim is judged by a
  second model reading the code.
- **They remember what your team decided.** Qodo keeps an index of past review
  decisions and conventions and draws on it. We record thumbs and resolved
  threads on GitHub and GitLab and report them per category on the server, but
  nothing applies them to the next review: you read the numbers and move
  `min_confidence` yourself ([details](docs/server-mode-design.md)).

An interactive review example and the comparison table are
**[on the site](https://groundtruth-code-review.github.io/groundtruth-code-review/#compared)**.
Read in October 2026 from [Qodo](https://www.qodo.ai/blog/we-built-a-state-of-the-art-rag-system-for-code-review-in-qodo-2-4-we-took-most-of-it-out/),
[CodeRabbit](https://www.coderabbit.ai/blog/how-coderabbit-delivers-accurate-ai-code-reviews-on-massive-codebases)
and the [Open Code Review README](https://github.com/alibaba/open-code-review).
¹ Several GitHub projects share this name; this is Alibaba's. Products change,
so if something here is out of date, [open an issue](https://github.com/groundtruth-code-review/groundtruth-code-review/issues).

## How it's put together

```
src/groundtruth_review/
├── context_engine/   # diff → exclusions → hunks → enclosing functions →
│                      # callers (2 steps) and callees → signature-change &
│                      # pure-deletion detection → per-file scoped context
├── quality_gate/      # quote grounding (+ off-by-few line snapping & base-
│                      # source deleted-line checks), per-finding skeptic pass,
│                      # fact-based fingerprinting, rank & cap
├── proof.py           # deterministic AST proofs (Python, TS/JS, Go signature
│                      # breaks + deleted symbols still called elsewhere)
├── sarif.py           # SARIF 2.1.0 static-analyzer ingestion (--sarif)
├── llm/               # native httpx drivers (Anthropic Messages w/ prompt
│                      # caching + OpenAI-compatible Chat Completions), retries,
│                      # local pricing table, real usage/cost tracking; zero gateway
├── reviewer.py        # PROPOSES findings (bounded concurrency per file) with
│                      # explanation + committable suggested_fix — least-trusted
│                      # module; quality_gate does the trusting
├── summary.py         # one cheap call that groups verified findings into a
│                      # summary comment — discards output if ungrounded
├── eval/              # replay labeled cases, grade caught / gated /
│                      # missed / false positive — `groundtruth eval`
├── git_source.py      # the only place that shells out to git
├── config.py          # .groundtruth.yml + rules loading from --base by default
│                      # (refusing live keys or endpoints in config files)
└── cli.py             # `groundtruth review` (--since, --sarif, --fail-on,
                       # --config-from-head) and `groundtruth eval`

adapters/
├── common.py          # shared summary markdown, committable ```suggestion
│                      # blocks, fingerprint/last-sha markers, 429/5xx retries
├── github/            # composite GitHub Action (batched PR Review, GHES
│                      # GITHUB_API_URL, incremental --since, thread auto-resolve)
├── gitlab/            # GitLab CI job (notes + positioned discussions)
└── bitbucket_cloud/   # Pipelines step (comments with inline anchors)
```

Each adapter holds only its own API. `adapters/common.py` holds the text, so
a wording fix reaches all three at once, and no adapter imports
`groundtruth` itself — they run the CLI and read its JSON.

Neither `context_engine` nor `quality_gate` imports anything platform-specific
— they take a diff and a repo path in, and return findings out. Every SCM and
every trigger (a CI job, a webhook server) is a thin adapter around that same
core, which is what makes "any platform, any model" a real property of the
design instead of a slogan. Three adapters are the proof rather than the
promise: each is a few dozen lines of API calls over the same JSON.

## Using it on GitHub

Add this workflow to any repo (`fetch-depth: 0` matters — the CLI needs full
history to diff against the base ref, not the default shallow clone):

```yaml
# .github/workflows/groundtruth.yml
on: pull_request
# A second push cancels the review still running for this PR, instead of
# racing it to write the summary comment last.
concurrency:
  group: groundtruth-${{ github.event.pull_request.number }}
  cancel-in-progress: true
permissions:
  contents: read
  pull-requests: write
jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with: { fetch-depth: 0 }
      - uses: groundtruth-code-review/groundtruth-code-review/adapters/github@main
        with: { model: anthropic/claude-sonnet-5 }
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
```

That's the whole install — one repo secret, one short workflow file. No
server, no database, no webhook to register. Inline findings (with committable
```` ```suggestion ```` fixes when available) batch into a single Pull Request
Review, `GITHUB_API_URL` works out of the box for GitHub Enterprise Server, and
optional action inputs (`fail-on`, `incremental`, `auto-resolve`) control exit
status, `--since` diffs, and auto-resolving fixed threads.

## Using it on GitLab

Copy [`adapters/gitlab/gitlab-ci.example.yml`](adapters/gitlab/gitlab-ci.example.yml)
into your `.gitlab-ci.yml`. Two settings matter: `GIT_DEPTH: 0`, because the
review diffs against the merge target a shallow clone does not contain, and a
project access token with `api` scope — `CI_JOB_TOKEN` cannot post notes.
Findings land as positioned discussions, the summary as one edited note.

## Using it on Bitbucket Cloud

Copy [`adapters/bitbucket_cloud/bitbucket-pipelines.example.yml`](adapters/bitbucket_cloud/bitbucket-pipelines.example.yml)
into your `bitbucket-pipelines.yml`. It needs `clone: depth: full` and a
fetch of the destination branch, which Pipelines gives you by name rather
than as a SHA. Findings land as inline-anchored comments.

## Running it in Kubernetes, or any container

There is no server to deploy and no Helm chart to install: a review is one
command that reads a diff and exits. What in-cluster CI needs is the image,
so a Tekton task, an Argo Workflows step or a Jenkins-on-Kubernetes agent can
run the review as a pod. To include the current Tree-sitter grammars, build
from this checkout with `docker build -t groundtruth-review:local .`. Make the
image available to your cluster and use its registry tag in the pod spec.

```yaml
image: groundtruth-review:local
args: ["review", "--repo", "/workspace", "--base", "origin/main", "--format", "json"]
env:
  - name: ANTHROPIC_API_KEY
    valueFrom:
      secretKeyRef: { name: groundtruth, key: api-key }
```

The image carries `git` and `ripgrep`, pre-bakes 15 Tree-sitter grammars for
air-gapped CI runs, runs as an unprivileged user, and its `Dockerfile` is
multi-stage: the runtime stage installs a wheel that only exists if lint, both
test suites and the eval thresholds passed first, so a failing suite cannot
produce a shippable image.

Inject the provider key from a real secrets manager — the `secretKeyRef`
above is the minimum, and External Secrets or a Vault agent is better. The
key is never read from config, only from the environment.

## Quickstart (CLI + library)

```bash
git clone https://github.com/groundtruth-code-review/groundtruth-code-review
cd groundtruth-code-review
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

The CLI works against any local git repo — no API key needed to see the
shape of the output, since `--dry-run` never calls the model:

```bash
groundtruth review --repo /path/to/some/repo --base main --head HEAD --dry-run --format text
```

With a real key set (`ANTHROPIC_API_KEY`, matching whatever `model:` your
`.groundtruth.yml` names), drop `--dry-run` to get real, verified findings:

```bash
groundtruth review --repo /path/to/some/repo --base main --head HEAD --format json
```

This example is copy-pasteable and runs as-is (no repo, no API key needed) —
it shows the context engine finding both the changed function *and* the
caller elsewhere in the tree that a diff-only review would never see:

```python
import tempfile
from pathlib import Path
from groundtruth_review.context_engine import build_context, parse_diff

diff_text = """diff --git a/invoice.py b/invoice.py
--- a/invoice.py
+++ b/invoice.py
@@ -1,2 +1,3 @@
 def calculate_discount(price):
-    return price * 0.9
+    rate = 0.9
+    return price * rate
"""
head_source = "def calculate_discount(price):\n    rate = 0.9\n    return price * rate\n"

with tempfile.TemporaryDirectory() as repo:
    Path(repo, "invoice.py").write_text(head_source)
    Path(repo, "checkout.py").write_text(
        "from invoice import calculate_discount\n\n"
        "def checkout(p):\n    return calculate_discount(p)\n"
    )

    ctx = build_context(
        repo_root=repo,
        diffmap=parse_diff(diff_text),
        head_sources={"invoice.py": head_source},
    )
    for block in ctx.blocks:
        print(block.label)
        print(block.text)
        print("---")

# invoice.py#L1-3 (changed)
# def calculate_discount(price):
#     rate = 0.9
#     return price * rate
# ---
# checkout.py#L3-4 (caller of calculate_discount)
# def checkout(p):
#     return calculate_discount(p)
# ---
```

## Configuration

Every setting has a working default, so the file is optional.

```yaml
# .groundtruth.yml — safe to commit: it can never hold a key
# Read from --base by default so a PR cannot weaken its own rules; pass
# --config-from-head during local development.
model: anthropic/claude-sonnet-5   # or openai/gpt-4o, ollama/qwen2.5-coder, ...
max_cost_per_run: 1.00             # safety ceiling for the whole run
min_confidence: 0.7                # the quality gate's bar
max_inline_comments: 10
context_token_budget: 25000        # context assembled per review
max_diff_tokens_per_call: 6000     # a bigger file is reviewed in hunk groups
summary: true                      # one cheap call to group the findings
proofs: true                       # post breaks the parser can prove, with no model call
caller_depth: 2                    # steps out to follow callers (1-3)
include_callees: true              # add definitions of what the new lines call
dimensions: [correctness, security, conventions]
use_default_excludes: true         # skip lockfiles, minified, generated, and vendored paths
exclude_paths: []                  # extra glob patterns to skip
max_concurrency: 4                 # bounded parallel file reviews & skeptic checks (1-16)
rules_file: .groundtruth-rules.md  # optional repo rules file (loaded from --base by default)

# Optional: different models for the checking stages. Unset means every stage
# uses `model`. The verifier can be a different provider (Claude proposes and
# GPT cross-examines, or the reverse) -- set both providers' keys.
# verify_model: openai/gpt-4o-mini
# summary_model: anthropic/claude-haiku-4-5-20251001

# Optional: sampling settings per model, mostly for reasoning models.
# model_params: {temperature: 1, top_p: 1, max_tokens: 16384}
```

Two rules are enforced, not just requested:

- **Keys are environment variables, always** — `ANTHROPIC_API_KEY`,
  `OPENAI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY`,
  `GROUNDTRUTH_API_KEY` and so on. The loader refuses a `.groundtruth.yml` that
  contains anything key-shaped, with an error naming the field. For a team or
  CI, inject keys from a secrets manager rather than a `.env` file
  (see `.env.example`).
- **Endpoints and config trust boundaries.** Endpoints are never read from
  `.groundtruth.yml` — where a key is sent is decided by whoever owns the key
  (`GROUNDTRUTH_BASE_URL` in the environment, or `--base-url` on the command
  line). In addition, `.groundtruth.yml` and `rules_file` are loaded from
  `--base` by default (`--config-from-head` opts into the working tree / head).

Use `--since <sha>` for incremental reviews (automatically falling back to
`--base...--head` after a rebase or force-push), `--sarif <path>` (repeatable)
to ingest external static-analyzer reports, and `--fail-on <severity>` /
`--fail-on-incomplete` to exit with code `2` after printing JSON / posting
comments. On GitHub, `adapters/github` batches inline findings into a single PR
Review, honors `GITHUB_API_URL` for GitHub Enterprise Server, and supports
`GROUNDTRUTH_INCREMENTAL` and `GROUNDTRUTH_AUTO_RESOLVE`.

Every setting, per-stage endpoints (NVIDIA's catalog, Azure, or any
OpenAI-compatible proxy/gateway), verifying with a different provider, and
sampling settings are in the
**[configuration guide](https://groundtruth-code-review.github.io/groundtruth-code-review/guide/configuration.html)**.

## Measuring it

A review tool you cannot measure is one nobody can improve. `cases/` holds
labeled diffs, and every case says which of two things it measures:

- **`pipeline`** — the gate and the context engine. The recorded model
  response is shaped to make one specific thing happen — a quote with its
  whitespace collapsed, a real line reported at the wrong number, two
  findings in one hunk — and the case checks the pipeline handles it.
  Offline only: a live model won't reproduce the exact mistake the case was
  built around.
- **`recall`** — a real bug a model should find on its own.

Be clear about what the offline run proves. Every recorded review already
contains the bug, so an offline "catch" means the pipeline let a known-good
finding through — it says nothing about whether a model would have found
it. That is what `--live` is for: the recorded answers are discarded and
your configured models have to find each bug themselves.

```bash
groundtruth eval --live --verify-model openai/gpt-4o-mini
```

Offline it runs free, with no key:

```bash
groundtruth eval --cases cases --min-catch 0.8 --max-fp 0.2
```

Every expected finding lands in one of three buckets, and the distinction
is the point: **caught** posted, **gated** proposed but rejected by a gate
stage, **missed** never proposed at all. Gated and missed both look like
silence and have opposite fixes — a stricter gate versus a weaker prompt or
thinner context. Posted findings matching nothing expected are false
positives. Both thresholds exit non-zero, so CI can gate a prompt or model
change on the bug catch rate instead of on a reading of the diff.

A case can also assert the opposite, with `expect_gated`: this finding must
be **proposed and then rejected**. Those are graded separately and never
counted in the catch rate — a case that exists to prove the gate works can
never be "caught", so counting it would cap the rate below 1.0 for
structural reasons and make `--min-catch` meaningless. A leak — something
reaching a pull request that a case says must be rejected — fails the run
outright, with no threshold to tune.

A gate case also names the **stage** that must do the rejecting. Without
that, a case built to prove the location check could pass because the quote
check got there first: the right outcome for the wrong reason, with the
location check never tested at all. That fails the run too.

## Development

```bash
pip install -e ".[dev]"
pytest                     # Postgres tests require GROUNDTRUTH_TEST_DB_URL and the server extra
pytest adapters            # the adapters, which import no package code: 83 tests
groundtruth eval --cases cases --min-catch 0.8 --max-fp 0.2   # 30 cases, 100% catch rate
pytest --cov=groundtruth_review   # with coverage
ruff check .
```

## License

MIT — see [LICENSE](LICENSE).

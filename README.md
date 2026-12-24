# groundtruth-review

**An AI code reviewer that proves what it claims.** Code written by one frontier
model, reviewed by another.

[![ci](https://github.com/groundtruth-code-review/groundtruth-code-review/actions/workflows/ci.yml/badge.svg)](https://github.com/groundtruth-code-review/groundtruth-code-review/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Groundtruth checks each finding against your code before it posts a pull
request comment. A second model call challenges AI findings. Parser proofs
and imported SARIF results skip that call. Git, Tree-sitter and caller search
supply context without a vector database.

Bring your own model and your own API key: Anthropic, OpenAI, Azure, NVIDIA
NIM, Groq, OpenRouter, Gemini, a fully local Ollama model, or any
OpenAI-compatible endpoint, picked by one config line. It runs in the CI you
already have on GitHub, GitLab and Bitbucket Cloud.

- **Cross-model review.** Write with Gemini Helium, review with Claude Opus 5.6, or
  any other pair. The reviewer is one config line.
- **Evidence with every finding.** Each one quotes real code on a changed line.
- **Cross-file awareness.** Callers in files the pull request never touched are
  checked too.
- **Parser proofs.** Broken signatures and deleted symbols in Python,
  TypeScript, JavaScript and Go are established by syntax tree.
- **Your keys, your infrastructure.** MIT-licensed, no telemetry, no per-seat fee.
- **Fixes you can commit.** Suggestions arrive as one-click GitHub suggestion blocks.
- **Optional history server.** Store reviews, collect feedback and get tuning
  recommendations ([server mode](https://groundtruth-code-review.github.io/groundtruth-code-review/guide/server-mode.html)).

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

Groundtruth is designed for *precision*: a short review your team can trust.
Two decisions follow from that:

1. **Context is deterministic, not retrieved.** Instead of embeddings and
   similarity search, the reviewer parses the actual changed function, finds
   its real callers (and what the new code calls) with a text search, and — if
   a function's signature changed — promotes those callers to *must-include*
   context. A caller still
   passing the old argument list is exactly the kind of bug this surfaces.
2. **Nothing posts unverified.** Each model finding must quote real code, get
   cross-examined by a second
   LLM call whose confidence is *multiplied* against the first — never
   averaged, because averaging lets a confident wrong answer outvote a
   skeptical right one — and clear a fingerprint check so re-runs never
   duplicate a comment or falsely mark a live bug resolved.

## What sets Groundtruth apart

| | How Groundtruth does it | What you get |
| --- | --- | --- |
| **Context** | Tree-sitter finds the changed function; text search finds its callers and what the new code calls. | The same diff gives the same context, and `--dry-run` shows it. |
| **Verification** | Quotes are matched to the code, locations to the diff, and a second model, optionally from another provider, can veto a claim. | Every posted finding has evidence, and every drop has a recorded reason. |
| **Proof** | Syntax trees establish signature breaks and calls to deleted symbols. SARIF 2.1.0 reports from `ruff`, `semgrep`, `golangci-lint` and others join the same review. | Deterministic findings beside AI findings, deduplicated and ranked. |
| **Security** | Code from the pull request is parsed, never executed. Recognized secrets are masked before any model call. Config loads from the base branch, and keys come from the environment. | A pull request cannot change its own review rules, and keys in your code are masked before they reach the model. |
| **Ownership** | Runs in your CI with your model and key, or offline with Ollama. Your code is never indexed in a remote cloud. | You choose the model, the spend limit and where code goes. |

See how it sits beside CodeRabbit, Qodo and Open Code Review in the
**[comparison on the site](https://groundtruth-code-review.github.io/groundtruth-code-review/#compared)**.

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

Review quality is measurable here. `cases/` holds
labeled diffs, and every case says which of two things it measures:

- **`pipeline`** — the gate and the context engine. The recorded model
  response is shaped to make one specific thing happen — a quote with its
  whitespace collapsed, a real line reported at the wrong number, two
  findings in one hunk — and the case checks the pipeline handles it.
  Offline only: a live model won't reproduce the exact mistake the case was
  built around.
- **`recall`** — a real bug a model should find on its own.

The offline run checks the pipeline: recorded findings go in, and the case
verifies that context, gating and proofs handle them correctly. Add `--live`
to measure your configured models, which then have to find each bug themselves.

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
groundtruth eval --cases cases --min-catch 0.8 --max-fp 0.2   # 31 cases, 100% catch rate
pytest --cov=groundtruth_review   # with coverage
ruff check .
```

## License

MIT — see [LICENSE](LICENSE).

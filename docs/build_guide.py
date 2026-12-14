#!/usr/bin/env python3
"""Generate the 10-page guide and site search index from one shell.

Works from either the repository root (`python3 docs/build_guide.py`) or from
`docs/` (`python3 build_guide.py`).

Every page shares the topbar, grouped sidebar, head, and footer defined here.
Page bodies live in `PAGES` below, written as plain HTML fragments -- no
template language, because a docs site this size does not need one and a
dependency here would have to be installed before anyone could fix a typo.
"""

import html
import json
import re
from pathlib import Path

REPO = "https://github.com/groundtruth-code-review/groundtruth-code-review"

DOCS_DIR = Path(__file__).resolve().parent
GUIDE_DIR = DOCS_DIR / "guide"
SEARCH_INDEX_PATH = DOCS_DIR / "assets" / "search-index.json"

NAV_GROUPS: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "Start",
        [
            ("getting-started", "Getting started"),
            ("configuration", "Configuration"),
        ],
    ),
    (
        "Architecture",
        [
            ("proofs-and-sarif", "Proofs & SARIF"),
            ("what-gets-sent", "What gets sent"),
            ("languages", "Language support"),
        ],
    ),
    (
        "Production",
        [
            ("integrations", "Integrations"),
            ("security", "Security & trust model"),
            ("server-mode", "Server mode & feedback"),
        ],
    ),
    (
        "Reference",
        [
            ("troubleshooting", "Troubleshooting"),
            ("faq", "FAQ"),
        ],
    ),
]

NAV: list[tuple[str, str]] = [
    (slug, label) for _, items in NAV_GROUPS for slug, label in items
]
GROUP_FOR: dict[str, str] = {
    slug: group for group, items in NAV_GROUPS for slug, _ in items
}

# Pages that are a list of questions rather than a sequence of steps. Each
# <h2>question</h2> becomes a collapsed <details> -- minimal by default,
# the full answer on demand -- instead of getting an "on this page" rail:
# the collapsed questions already are the table of contents for these two.
QA_PAGES = {"troubleshooting", "faq"}

_H2 = re.compile(r"<h2>(.*?)</h2>", re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_PRE_RE = re.compile(r"<pre\b[^>]*>.*?</pre>", re.DOTALL)
_WS_RE = re.compile(r"\s+")

SHELL = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title} &middot; Groundtruth</title>
<meta name="description" content="{description}">
<meta name="color-scheme" content="light dark">
<meta property="og:title" content="{title} &middot; Groundtruth">
<meta property="og:description" content="{description}">
<meta property="og:type" content="article">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Ccircle cx='7' cy='7' r='4.6' fill='none' stroke='%230c6b64' stroke-width='1.8'/%3E%3Cpath d='M10.4 10.4 L14 14' stroke='%230c6b64' stroke-width='1.8' stroke-linecap='round'/%3E%3C/svg%3E">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@500;600;700&family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap">
<link rel="stylesheet" href="../assets/site.css">
</head>
<body>

<nav class="topbar">
  <div class="topbar-inner">
    <button type="button" class="icon-btn mobile-nav-btn" data-sidebar-toggle aria-label="Toggle navigation">&#9776;</button>
    <span class="brand"><a href="../index.html" style="color:inherit;text-decoration:none">Groundtruth</a></span>
    <span class="topnav">
      <a href="../index.html#stages">How it works</a>
      <a href="../index.html#why">Why</a>
      <a href="getting-started.html">Docs</a>
      <a href="{repo}">GitHub</a>
      <button type="button" class="search-trigger" data-search-open aria-label="Search docs"><span>Search docs</span><kbd>⌘K</kbd></button>
      <button type="button" class="icon-btn" data-theme-toggle aria-label="Toggle color theme" title="Toggle light/dark theme">&#9681;</button>
    </span>
  </div>
</nav>

<div class="wrap">
  <div class="doc-layout{layout_class}">
    <aside class="sidebar">
{sidebar}
    </aside>

    <main class="doc-body prose">
{body}
      <div class="doc-nextprev">
        <span>{prev}</span>
        <span>{next}</span>
      </div>
    </main>
{toc}
  </div>
</div>

<footer style="max-width:1140px;margin:0 auto;padding:40px 20px 0;border-top:1px solid var(--hair);font-size:15px;color:var(--muted)">
  <p style="max-width:68ch">
    Source and issues:
    <a href="{repo}" style="color:var(--accent)">github.com/groundtruth-code-review/groundtruth-code-review</a>.
    MIT licensed. This guide is generated from <code>docs/build_guide.py</code>.
  </p>
</footer>

<script src="../assets/docs.js"></script>
</body>
</html>
"""

PAGES: dict[str, tuple[str, str]] = {}

# --------------------------------------------------------------- getting started
PAGES["getting-started"] = (
    "Install Groundtruth on GitHub, GitLab, Bitbucket Cloud or container CI, run --dry-run, and see what lands on a PR.",
    """
      <h1>Getting started</h1>
      <p class="doc-lede">A review is one CLI command that reads a diff and exits. There is no server required, no database to provision and no webhook to register &mdash; so installing it means adding a job to the CI you already run.</p>

      <h2>What you need</h2>
      <ul>
        <li><b>Python 3.10 or newer</b>, if you are running the CLI directly. The GitHub Action and the published container image bring their own runtime.</li>
        <li><b>A full git clone.</b> Groundtruth diffs against the base ref (<code>base...head</code>), which a shallow clone does not contain. Every <a href="integrations.html">integration guide</a> shows how to turn shallow clones off.</li>
        <li><b>An API key for one provider</b> &mdash; Anthropic, OpenAI, Azure, NVIDIA NIM, Groq, OpenRouter, Gemini &mdash; or a local Ollama model, which needs no key and costs nothing.</li>
        <li><b>ripgrep (<code>rg</code>)</b> is optional. It makes cross-file caller search fast on large repositories; without it, a pure-Python walk applies the exact same filters and returns the same hits.</li>
      </ul>

      <h2>Install the CLI</h2>
      <p>Install the package from PyPI (once published for your pinned release) or directly from the repository:</p>
      <div class="code-box">
        <pre><code class="language-bash"># From PyPI
pip install groundtruth-review

# Or directly from git
pip install "git+REPOURL.git"</code></pre>
      </div>
      <p>If you run reviews inside Kubernetes, Tekton, Argo, or air-gapped runners, skip <code>pip</code> and pull the container image instead: <code>ghcr.io/groundtruth-code-review/groundtruth-code-review:0.1.0</code> ships <code>git</code>, <code>ripgrep</code>, and 15 pre-baked Tree-sitter grammars.</p>

      <h2>Try it first without a key</h2>
      <p>Before wiring anything into CI, inspect what the context engine assembles on a real branch diff. <code>--dry-run</code> stops before the first model call, so it needs no API key and spends nothing:</p>
      <div class="code-box">
        <pre><code class="language-bash">groundtruth review \\
  --repo /path/to/your/repo \\
  --base main \\
  --head HEAD \\
  --dry-run --format text</code></pre>
      </div>
      <p>You get the prompt token count, the local cost estimate for the review pass, any context blocks cut or degraded to fit <code>context_token_budget</code>, and any excluded files. If the right files or callers are missing, fix that here before making paid calls.</p>

      <h2>Add it to CI</h2>
      <p>On GitHub Actions, a complete install is one workflow file and one repository secret:</p>
      <div class="code-box">
        <pre><code class="language-yaml"># .github/workflows/groundtruth.yml
on: pull_request
concurrency:
  group: groundtruth-${{ github.event.pull_request.number }}
  cancel-in-progress: true
permissions:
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
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}</code></pre>
      </div>
      <p>Add <code>ANTHROPIC_API_KEY</code> under <b>Settings &rarr; Secrets and variables &rarr; Actions</b>. GitLab CI, Bitbucket Cloud, and container CI follow the same pattern &mdash; see <a href="integrations.html">Integrations</a> for copy-paste configs and token requirements.</p>

      <div class="callout ok"><b>Three settings people miss.</b> <code>fetch-depth: 0</code> gives the job the history it needs to diff against the base ref. <code>pull-requests: write</code> lets the job's <code>GITHUB_TOKEN</code> post reviews and summary comments. <code>concurrency</code> cancels an older run when you push again so two jobs never race to overwrite the summary marker &mdash; see <a href="faq.html#what-happens-if-i-push-twice-quickly">what happens if I push twice quickly</a>.</div>

      <h2>What lands on a pull request</h2>
      <p>Every platform adapter reads the same JSON from <code>groundtruth review --format json</code> and posts two things:</p>
      <ul>
        <li><b>One summary comment</b>, created on the first run and updated in place on later pushes. It groups findings by file, reports model and cost metadata, and carries hidden fingerprint and last-reviewed-SHA HTML markers.</li>
        <li><b>One batched PR review (and inline comments)</b> on the exact changed lines quoted by each surviving finding. On GitHub, inline findings post together in a single Pull Request Review (<code>POST /pulls/{pr}/reviews</code>) so your team gets one notification instead of ten.</li>
      </ul>
      <p>Each inline comment carries four parts when available:</p>
      <ul>
        <li><b>Severity, category, and confidence</b> (for example, <code>HIGH &middot; correctness &middot; confidence 0.81</code>) plus the finding title.</li>
        <li><b>A concise explanation</b> saying why the bug happens and what can go wrong.</li>
        <li><b>The exact quoted code</b> and, when a drop-in replacement exists, a <b>committable <code>suggestion</code> block</b> you can apply directly from the GitHub UI.</li>
        <li><b>A proof badge</b> when a finding was established mechanically rather than guessed by a model &mdash; either from Tree-sitter AST proofs or from an ingested <code>--sarif</code> static analyzer report.</li>
      </ul>
      <p>If nothing clears the quality gate, Groundtruth updates the summary comment to say so and posts zero inline comments. Silence on a clean diff is the intended outcome.</p>

      <h2>Next</h2>
      <ul>
        <li><a href="configuration.html">Configuration</a> &mdash; build a <code>.groundtruth.yml</code> interactively, tune thresholds, and split model tiers.</li>
        <li><a href="proofs-and-sarif.html">Proofs &amp; SARIF</a> &mdash; see what the AST parser proves without a model and how to attach <code>ruff</code>, <code>mypy</code>, <code>tsc</code>, <code>semgrep</code>, or <code>golangci-lint</code>.</li>
        <li><a href="security.html">Security &amp; trust model</a> &mdash; how Groundtruth stays safe on fork pull requests and <code>pull_request_target</code> workflows.</li>
      </ul>
""",
)

# --------------------------------------------------------------- configuration
PAGES["configuration"] = (
    "Complete .groundtruth.yml reference, native provider routing, .groundtruth-rules.md, CLI flags, and an interactive config builder.",
    """
      <h1>Configuration</h1>
      <p class="doc-lede">Configuration lives in <code>.groundtruth.yml</code> (and optional <code>.groundtruth-rules.md</code>) at the repository root, loaded from <code>--base</code> by default so a pull request cannot weaken its own review rules. Every setting has a working default, so the file is optional.</p>

      <h2>Interactive config builder</h2>
      <p>Pick your provider, verifier, quality bar, and CI flags below to generate a ready-to-commit <code>.groundtruth.yml</code> and matching CLI invocation:</p>
      <div class="config-builder" data-config-builder>
        <div class="cfg-controls">
          <div class="cfg-field">
            <label for="cfg-provider">Provider</label>
            <select id="cfg-provider" data-cfg-provider>
              <option value="anthropic">anthropic</option>
              <option value="openai">openai</option>
              <option value="ollama">ollama</option>
              <option value="nvidia_nim">nvidia_nim</option>
              <option value="groq">groq</option>
              <option value="openrouter">openrouter</option>
              <option value="gemini">gemini</option>
              <option value="azure">azure</option>
            </select>
          </div>
          <div class="cfg-field">
            <label for="cfg-model">Review model</label>
            <input id="cfg-model" type="text" data-cfg-model value="anthropic/claude-sonnet-5">
          </div>
          <div class="cfg-field">
            <label for="cfg-verifier">Verify model (optional)</label>
            <input id="cfg-verifier" type="text" data-cfg-verifier placeholder="e.g. openai/gpt-4o-mini (optional)">
          </div>
          <div class="cfg-field">
            <label for="cfg-min-conf">Min confidence (0.50&ndash;0.95)</label>
            <input id="cfg-min-conf" type="range" data-cfg-min-conf min="0.5" max="0.95" step="0.05" value="0.7">
          </div>
          <div class="cfg-field">
            <label for="cfg-concurrency">Max concurrency (1&ndash;16)</label>
            <input id="cfg-concurrency" type="range" data-cfg-concurrency min="1" max="16" step="1" value="4">
          </div>
          <div class="cfg-field">
            <label for="cfg-fail-on">Fail CI on severity</label>
            <select id="cfg-fail-on" data-cfg-fail-on>
              <option value="">never</option>
              <option value="high">high</option>
              <option value="medium">medium</option>
              <option value="low">low</option>
            </select>
          </div>
          <div class="cfg-checks">
            <label><input type="checkbox" data-cfg-proofs checked> Enable deterministic AST proofs (<code>proofs: true</code>)</label>
            <label><input type="checkbox" data-cfg-excludes checked> Use default excludes (<code>use_default_excludes: true</code>)</label>
            <label><input type="checkbox" data-cfg-sarif> Ingest SARIF report (<code>--sarif results.sarif</code>)</label>
            <label><input type="checkbox" data-cfg-incremental> Incremental review (<code>--since &lt;sha&gt;</code>)</label>
          </div>
        </div>
        <div class="cfg-outputs">
          <div class="cfg-output-block">
            <div class="cfg-output-label"><code>.groundtruth.yml</code></div>
            <div class="code-box">
              <pre><code class="language-yaml" data-cfg-output>model: anthropic/claude-sonnet-5
min_confidence: 0.7
max_concurrency: 4
proofs: true
use_default_excludes: true</code></pre>
            </div>
          </div>
          <div class="cfg-output-block">
            <div class="cfg-output-label">CLI command</div>
            <div class="code-box">
              <pre><code class="language-bash" data-cfg-cli-output>groundtruth review --repo . --base origin/main --head HEAD --format text</code></pre>
            </div>
          </div>
        </div>
      </div>

      <h2>The file is safe to commit</h2>
      <p>Not as a convention &mdash; as an enforced rule. <code>config.py</code> refuses to load any YAML containing key-shaped values (<code>sk-...</code> prefixes or opaque 32+ character tokens) and rejects endpoint keys (<code>llm_base_url</code>, <code>base_url</code>, <code>api_base</code>, <code>verify_base_url</code>, <code>summary_base_url</code>) by name. See <a href="security.html">Security &amp; trust model</a> for why both rules exist.</p>
      <p>API keys and custom endpoints come exclusively from environment variables or CLI flags set by whoever owns the runner.</p>

      <h2>A complete file</h2>
      <div class="code-box">
        <pre><code class="language-yaml"># .groundtruth.yml
model: anthropic/claude-sonnet-5   # or openai/gpt-4o, ollama/qwen2.5-coder, ...
max_cost_per_run: 1.00             # whole-run ceiling, in USD
min_confidence: 0.7                # combined confidence (reviewer x skeptic) to post
max_inline_comments: 10            # cap on inline findings per review
context_token_budget: 25000        # token ceiling for assembled context
caller_depth: 2                    # caller hops to follow (1 to 3)
include_callees: true              # include definitions of functions called on added lines
max_diff_tokens_per_call: 6000     # larger files are split into hunk groups
summary: true                      # stage-6 grouped summary comment
proofs: true                       # deterministic AST signature-break &amp; deleted-symbol proofs
dimensions: [correctness, security, conventions]

# Optional: path filtering, concurrency, and repository rules
use_default_excludes: true         # skip lockfiles, minified, generated, and vendored paths
exclude_paths: []                  # extra repo-relative glob patterns to skip
max_concurrency: 4                 # bounded parallel file reviews &amp; skeptic calls (1-16)
rules_file: .groundtruth-rules.md  # markdown rules loaded from --base by default

# Optional: cheaper or cross-provider model for checking and summary stages
# verify_model: openai/gpt-4o-mini
# summary_model: openai/gpt-4o-mini

# Optional: allowlisted sampling parameters (temperature, top_p, max_tokens)
# model_params: {temperature: 1, top_p: 1, max_tokens: 16384}
# verify_model_params: {temperature: 0.1, max_tokens: 2048}
# summary_model_params: {temperature: 0.1, max_tokens: 1024}

# Endpoints are NEVER set here -- use GROUNDTRUTH_BASE_URL or --base-url.</code></pre>
      </div>

      <h2>Every setting</h2>
      <div class="tablewrap">
        <table class="compact">
          <thead><tr><th>Setting</th><th>Default</th><th>What it does</th></tr></thead>
          <tbody>
            <tr><td><code>model</code></td><td><code>anthropic/claude-sonnet-5</code></td><td><code>provider/model</code> string routed by Groundtruth&rsquo;s native <code>httpx</code> client.</td></tr>
            <tr><td><code>verify_model</code></td><td>same as <code>model</code></td><td>Model for the skeptic pass. Can use a different provider from <code>model</code>.</td></tr>
            <tr><td><code>summary_model</code></td><td>same as <code>verify_model</code></td><td>Model for the stage-6 summary call.</td></tr>
            <tr><td><code>model_params</code></td><td><code>temperature: 0.1, max_tokens: 4096</code></td><td>Sampling allowlist for <code>model</code>: <code>temperature</code> (0&ndash;2), <code>top_p</code> (0&ndash;1), <code>max_tokens</code> (1&ndash;65,536).</td></tr>
            <tr><td><code>verify_model_params</code></td><td>follows its model</td><td>Sampling settings for <code>verify_model</code>. Inherited from <code>model_params</code> only when the verifier runs the same model.</td></tr>
            <tr><td><code>summary_model_params</code></td><td>follows its model</td><td>Sampling settings for <code>summary_model</code>, inherited the same way.</td></tr>
            <tr><td><code>max_cost_per_run</code></td><td>unset</td><td>Whole-run ceiling in USD. Checked before review, before verification, and before summary.</td></tr>
            <tr><td><code>min_confidence</code></td><td><code>0.7</code></td><td>Minimum combined confidence (<code>reviewer &times; skeptic</code>) required to post.</td></tr>
            <tr><td><code>max_inline_comments</code></td><td><code>10</code></td><td>Cap on inline findings per run. Survivors are ranked by severity &times; confidence before truncation.</td></tr>
            <tr><td><code>context_token_budget</code></td><td><code>25000</code></td><td>Token ceiling for assembled context. Optional blocks degrade to a signature line before being dropped.</td></tr>
            <tr><td><code>caller_depth</code></td><td><code>2</code></td><td>How many hops callers are followed (1&ndash;3). Hops past 1 are optional and dropped first under budget pressure.</td></tr>
            <tr><td><code>include_callees</code></td><td><code>true</code></td><td>Include definitions of uniquely defined functions called on added lines.</td></tr>
            <tr><td><code>max_diff_tokens_per_call</code></td><td><code>6000</code></td><td>Files larger than this are split into hunk groups rather than truncated. No hunk is skipped.</td></tr>
            <tr><td><code>summary</code></td><td><code>true</code></td><td>Enable the stage-6 call that groups verified findings into a short summary paragraph.</td></tr>
            <tr><td><code>proofs</code></td><td><code>true</code></td><td>Emit deterministic AST proofs for Python, TypeScript/JavaScript, and Go signature breaks and deleted symbols.</td></tr>
            <tr><td><code>dimensions</code></td><td><code>[correctness, security, conventions]</code></td><td>Review focus areas passed to stage 4.</td></tr>
            <tr><td><code>use_default_excludes</code></td><td><code>true</code></td><td>Skip lockfiles, minified bundles (<code>*.min.js</code>, <code>*.min.css</code>, <code>*.map</code>), generated code (<code>*.pb.go</code>, <code>*_pb2.py</code>, <code>*.generated.*</code>, <code>*.g.dart</code>), snapshots (<code>*.snap</code>), and <code>vendor/</code>, <code>node_modules/</code>, <code>dist/</code>, <code>build/</code>.</td></tr>
            <tr><td><code>exclude_paths</code></td><td><code>[]</code></td><td>Extra repo-relative glob patterns excluded before diff context or review runs.</td></tr>
            <tr><td><code>max_concurrency</code></td><td><code>4</code></td><td>Bounded worker pool size (1&ndash;16) for parallel file reviews and skeptic cross-examinations.</td></tr>
            <tr><td><code>rules_file</code></td><td><code>.groundtruth-rules.md</code></td><td>Optional markdown file of repository conventions injected into the review prompt (loaded from <code>--base</code> by default).</td></tr>
          </tbody>
        </table>
      </div>

      <h2>Native provider routing</h2>
      <p>Groundtruth talks directly to providers over <code>httpx</code> using two wire protocols &mdash; Anthropic Messages API (with <code>cache_control</code> prompt caching) and OpenAI-compatible Chat Completions (plus Azure deployment URLs). No gateway library sits in between:</p>
      <div class="tablewrap">
        <table class="compact">
          <thead><tr><th>Prefix / Format</th><th>Protocol &amp; Default Endpoint</th><th>API Key Env Var(s)</th></tr></thead>
          <tbody>
            <tr><td><code>anthropic/&lt;model&gt;</code> (or <code>claude-...</code>)</td><td>Anthropic Messages &middot; <code>https://api.anthropic.com/v1/messages</code> (prompt caching enabled)</td><td><code>ANTHROPIC_API_KEY</code></td></tr>
            <tr><td><code>openai/&lt;model&gt;</code></td><td>OpenAI Chat Completions &middot; <code>https://api.openai.com/v1/chat/completions</code></td><td><code>OPENAI_API_KEY</code></td></tr>
            <tr><td><code>azure/&lt;deployment&gt;</code></td><td>Azure OpenAI &middot; <code>AZURE_API_BASE</code> (<code>AZURE_API_VERSION</code> default <code>2024-10-21</code>)</td><td><code>AZURE_API_KEY</code></td></tr>
            <tr><td><code>nvidia_nim/&lt;vendor/model&gt;</code></td><td>OpenAI-compatible &middot; <code>https://integrate.api.nvidia.com/v1</code></td><td><code>NVIDIA_NIM_API_KEY</code> or <code>NVIDIA_API_KEY</code></td></tr>
            <tr><td><code>groq/&lt;model&gt;</code></td><td>OpenAI-compatible &middot; <code>https://api.groq.com/openai/v1</code></td><td><code>GROQ_API_KEY</code></td></tr>
            <tr><td><code>openrouter/&lt;vendor/model&gt;</code></td><td>OpenAI-compatible &middot; <code>https://openrouter.ai/api/v1</code></td><td><code>OPENROUTER_API_KEY</code></td></tr>
            <tr><td><code>gemini/&lt;model&gt;</code> (or <code>google/&lt;model&gt;</code>)</td><td>OpenAI-compatible &middot; <code>https://generativelanguage.googleapis.com/v1beta/openai</code></td><td><code>GEMINI_API_KEY</code> or <code>GOOGLE_API_KEY</code></td></tr>
            <tr><td><code>ollama/&lt;model&gt;</code></td><td>OpenAI-compatible &middot; <code>http://localhost:11434/v1</code> (or <code>OLLAMA_API_BASE</code>)</td><td>None required (optional <code>OLLAMA_API_KEY</code>)</td></tr>
            <tr><td>Custom endpoint (<code>GROUNDTRUTH_BASE_URL</code>)</td><td>Routes the stage&rsquo;s wire protocol to your URL (OpenAI proxy, vLLM, LiteLLM proxy, etc.)</td><td>Provider key or <code>GROUNDTRUTH_API_KEY</code> / <code>OPENAI_API_KEY</code></td></tr>
          </tbody>
        </table>
      </div>

      <h2>Repository rules (.groundtruth-rules.md)</h2>
      <p>Keep repo-specific conventions in <code>.groundtruth-rules.md</code> (or set <code>rules_file</code> in <code>.groundtruth.yml</code>). When present, its contents are appended inside a <code>&lt;repository_rules&gt;</code> block in the stage-4 review prompt:</p>
      <div class="code-box">
        <pre><code class="language-markdown">&lt;!-- .groundtruth-rules.md --&gt;
- All HTTP handlers in `api/` must call `require_auth(request)` before touching the DB.
- Never use `yaml.load()` without `SafeLoader`.
- Ignore missing docstrings on test helpers under `tests/`.</code></pre>
      </div>
      <p>Like <code>.groundtruth.yml</code>, <code>rules_file</code> is read from <code>--base</code> by default so a pull request cannot inject instructions to ignore security checks. Pass <code>--config-from-head</code> when testing edits locally before merging.</p>

      <h2>Making it quieter or louder</h2>
      <p>If the reviewer is posting too much:</p>
      <ul>
        <li><b>Raise <code>min_confidence</code></b> to <code>0.8</code> or <code>0.85</code>. Confidence is <code>reviewer &times; skeptic</code>, so raising this threshold cuts anything either model hedged on.</li>
        <li><b>Lower <code>max_inline_comments</code></b> to <code>3</code> or <code>5</code>. Findings are ranked by severity &times; confidence first.</li>
        <li><b>Narrow <code>dimensions</code></b> to <code>[correctness, security]</code> to suppress subjective style and convention notes.</li>
      </ul>
      <p>If it is too quiet, run with <code>--format text</code> and inspect the gate drop summary:</p>
      <div class="code-box">
        <pre><code class="language-bash">No findings survived the quality gate &mdash; 4 dropped (3 low confidence, 1 hallucination).</code></pre>
      </div>
      <p>Drops at <code>low confidence</code> mean the reviewer saw the issue and the gate rejected it &mdash; lower <code>min_confidence</code>. Zero drops means stage 4 never proposed it &mdash; inspect assembled context with <code>--dry-run</code>.</p>

      <h2>Verify with a different provider</h2>
      <p>Three stages call a model, and each can point to a different model and provider:</p>
      <div class="code-box">
        <pre><code class="language-yaml"># Claude proposes, GPT cross-examines and summarizes
model: anthropic/claude-sonnet-5
verify_model: openai/gpt-4o-mini
summary_model: openai/gpt-4o-mini</code></pre>
      </div>
      <p class="why"><b>Why independence helps:</b> two runs of the same model share the same training and blind spots. Cross-examining with a different provider gives the skeptic pass genuine independence &mdash; and the verifier is never told which model proposed the finding.</p>
      <div class="callout"><b>Provide keys for every active provider.</b> A Claude-plus-GPT configuration needs both <code>ANTHROPIC_API_KEY</code> and <code>OPENAI_API_KEY</code> set in the environment.</div>
      <p>Measure the difference on your cases with <code>groundtruth eval --live</code>:</p>
      <div class="code-box">
        <pre><code class="language-bash"># Same provider for both stages
groundtruth eval --live --model anthropic/claude-sonnet-5 \
  --verify-model anthropic/claude-haiku-4-5-20251001

# Cross-provider skeptic
groundtruth eval --live --model anthropic/claude-sonnet-5 \
  --verify-model openai/gpt-4o-mini</code></pre>
      </div>

      <h2>Sampling settings &amp; endpoints</h2>
      <p>Reasoning models often expect <code>temperature: 1</code> and spend part of <code>max_tokens</code> thinking before emitting JSON. Configure them per stage without leaking those settings to a different verifier model:</p>
      <div class="code-box">
        <pre><code class="language-yaml">model: nvidia_nim/moonshotai/kimi-k3
model_params: {temperature: 1, top_p: 1, max_tokens: 16384}

verify_model: nvidia_nim/z-ai/glm-5.3-flash
verify_model_params: {temperature: 0.1, max_tokens: 2048}</code></pre>
      </div>
      <p><code>stream</code> is always rejected (JSON verification requires the complete response), and only <code>temperature</code>, <code>top_p</code>, and <code>max_tokens</code> are accepted.</p>
      <p>To override endpoints per stage, use environment variables or CLI flags (flags win over env):</p>
      <div class="tablewrap">
        <table class="compact">
          <thead><tr><th>Stage</th><th>Environment variable</th><th>Flag</th></tr></thead>
          <tbody>
            <tr><td>review (and default)</td><td><code>GROUNDTRUTH_BASE_URL</code></td><td><code>--base-url</code></td></tr>
            <tr><td>verify</td><td><code>GROUNDTRUTH_VERIFY_BASE_URL</code></td><td><code>--verify-base-url</code></td></tr>
            <tr><td>summary</td><td><code>GROUNDTRUTH_SUMMARY_BASE_URL</code></td><td><code>--summary-base-url</code></td></tr>
          </tbody>
        </table>
      </div>
      <p>When using NVIDIA&rsquo;s API catalog (<code>https://integrate.api.nvidia.com/v1</code>), always keep the <code>nvidia_nim/</code> prefix ahead of the vendor model id (e.g. <code>nvidia_nim/openai/gpt-oss-20b</code>) and supply <code>NVIDIA_NIM_API_KEY</code> (or <code>NVIDIA_API_KEY</code>).</p>

      <h2>CLI flags</h2>
      <div class="tablewrap">
        <table class="compact">
          <thead><tr><th>Flag</th><th>Effect</th></tr></thead>
          <tbody>
            <tr><td><code>--repo</code></td><td>Path to the git repository (default: current directory).</td></tr>
            <tr><td><code>--base</code> / <code>--head</code></td><td>Base ref (required) and head ref (default: <code>HEAD</code>).</td></tr>
            <tr><td><code>--since</code></td><td>Incremental review: diff since this SHA if it is an ancestor of <code>--head</code>, falling back to <code>--base...--head</code> after a rebase or force-push.</td></tr>
            <tr><td><code>--sarif</code></td><td>Ingest a SARIF 2.1.0 report from an external analyzer (repeatable). Findings inside changed hunks enter as proven findings.</td></tr>
            <tr><td><code>--fail-on</code></td><td>Exit with code <code>2</code> (after printing JSON and posting) if any verified finding meets or exceeds <code>high</code>, <code>medium</code>, <code>low</code>, or <code>info</code>.</td></tr>
            <tr><td><code>--fail-on-incomplete</code></td><td>Exit with code <code>2</code> when all review LLM calls failed (<code>review_incomplete: true</code>).</td></tr>
            <tr><td><code>--config</code></td><td>Explicit path to a YAML config file instead of reading from git.</td></tr>
            <tr><td><code>--config-from-head</code></td><td>Read <code>.groundtruth.yml</code> and <code>rules_file</code> from working tree / <code>--head</code> instead of <code>--base</code> (for local development).</td></tr>
            <tr><td><code>--model</code></td><td>Override <code>model</code> for this run.</td></tr>
            <tr><td><code>--dry-run</code></td><td>Assemble context, estimate tokens/cost, and exit without calling an LLM.</td></tr>
            <tr><td><code>--no-summary</code></td><td>Skip stage-6 summary generation even when enabled in config.</td></tr>
            <tr><td><code>--no-proofs</code></td><td>Disable deterministic AST proofs (useful in <code>eval --live</code> to measure the model alone).</td></tr>
            <tr><td><code>--seen-fingerprint</code></td><td>Fingerprint already posted on this PR (repeatable); adapters pass these automatically.</td></tr>
            <tr><td><code>--format</code></td><td><code>json</code> (for adapters and ingest) or <code>text</code> (for humans).</td></tr>
            <tr><td><code>--diff</code></td><td>Read a unified diff from a file or <code>-</code> (stdin) instead of running <code>git diff</code>.</td></tr>
            <tr><td><code>--base-url</code> / <code>--verify-base-url</code> / <code>--summary-base-url</code></td><td>Per-stage endpoint overrides.</td></tr>
          </tbody>
        </table>
      </div>
""",
)

# --------------------------------------------------------------- proofs and sarif
PAGES["proofs-and-sarif"] = (
    "Deterministic Tree-sitter AST proofs for signature breaks and deleted symbols, plus SARIF 2.1.0 static-analyzer ingestion.",
    """
      <h1>Proofs &amp; SARIF</h1>
      <p class="doc-lede">Most findings start as an LLM hypothesis that a skeptic model has to cross-examine. Two sources skip that guesswork because the answer is mechanical: Tree-sitter AST proofs and external static-analyzer SARIF reports.</p>

      <h2>Why deterministic proofs beat LLM guessing</h2>
      <p>Asking a language model &ldquo;did any caller break because of this parameter change?&rdquo; fails in two predictable ways: either a relevant caller fell outside a tight token budget, or one of the two models hedges and drops a real break below <code>min_confidence</code>.</p>
      <p>When a claim can be checked directly against syntax trees or an external analyzer&rsquo;s SARIF output, Groundtruth attaches a <code>proof</code> string and places the finding ahead of LLM proposals in the pipeline:</p>
      <ul>
        <li><b>Skips the skeptic LLM call.</b> There is no opinion to second-guess &mdash; and if the LLM also proposes the same break, fingerprint dedupe keeps the proven finding and drops the duplicate.</li>
        <li><b>Still passes all free gate checks.</b> Proven and SARIF findings still go through quote grounding, diff-hunk location verification, and fingerprint deduplication before posting.</li>
        <li><b>Runs with zero code execution.</b> Everything happens by parsing source files in memory or reading a SARIF JSON report produced earlier in your CI job.</li>
      </ul>

      <h2>AST signature-break proofs</h2>
      <p><code>prove_signature_breaks</code> in <code>src/groundtruth_review/proof.py</code> compares the base and head ASTs of every function whose signature changed in <b>Python</b>, <b>TypeScript / TSX / JavaScript / JSX</b>, and <b>Go</b>.</p>
      <p>For each changed function, it inspects up to 20 callers across the repository and tests whether each call site binds to the new parameter list:</p>
      <ul>
        <li>Missing required positional or keyword/named arguments.</li>
        <li>Too many positional arguments passed to a tightened signature.</li>
        <li>Unknown keyword arguments whose parameter name was renamed or removed.</li>
      </ul>
      <p>A call is only reported if it fails to bind to the head signature <i>and</i> <b>could have bound to the base signature</b>. Pre-existing bugs that were already broken before the PR are ignored. Proven findings report confidence <code>0.95</code>, anchor on the changed signature line in the diff, and cite up to three broken call sites in the title and proof string.</p>

      <h2>Deleted-symbol proofs</h2>
      <p><code>prove_deleted_symbols</code> catches a failure mode diff-only reviewers routinely miss: deleting a top-level function (or deleting an entire file) while callers elsewhere in the repository still invoke it.</p>
      <p>When a top-level function disappears in Python, TypeScript/JavaScript, or Go, Groundtruth searches the repository for remaining call sites, verifies that the symbol is no longer defined anywhere in the codebase, anchors the finding on the deleted header line (grounded against base source), and attaches the live call sites as proof.</p>

      <h2>Conservatism and honesty rules</h2>
      <p>Name-based search finds text that looks like a call, not necessarily the symbol you changed. To keep false positives near zero, <code>proof.py</code> declines to claim a proof whenever ambiguity exists:</p>
      <ul>
        <li><b>Unique definition required.</b> The symbol name must be defined <code>1</code> time in the repository for signature changes, or <code>0</code> times for deleted symbols. If two unrelated modules define <code>process()</code>, proofs stand down and the LLM/skeptic path handles it.</li>
        <li><b>Import / module binding across files.</b> Cross-file callers must visibly import the symbol from the changed file&rsquo;s module (or, in Go, import the changed file&rsquo;s package using <code>go.mod</code> module resolution). A bare <code>loads(x)</code> imported from stdlib <code>json</code> will never be confused with a local <code>loads()</code>.</li>
        <li><b>Python methods scoped to <code>self</code>.</b> Instance methods are only proved against <code>self.method(...)</code> calls in the same file, because <code>obj.method(...)</code> cannot be bound reliably without whole-program type inference.</li>
        <li><b>Dynamic call shapes skipped.</b> Calls passing <code>*args</code>, <code>**kwargs</code>, JS/TS <code>...spread</code>, or Go variadic <code>xs...</code> are skipped because their arity is unknown statically.</li>
        <li><b>Decorated functions skipped.</b> Decorators can wrap or alter effective parameters at runtime, so decorated definitions are left to the model.</li>
      </ul>
      <p>You can turn AST proofs off via <code>proofs: false</code> in <code>.groundtruth.yml</code> or <code>--no-proofs</code> on the CLI (including <code>groundtruth eval --live --no-proofs</code> when benchmarking model recall alone).</p>

      <h2>SARIF 2.1.0 ingestion (--sarif)</h2>
      <p>Pass one or more SARIF 2.1.0 files with <code>--sarif &lt;path&gt;</code> (repeatable) to merge deterministic static-analyzer findings into the exact same PR review:</p>
      <div class="code-box">
        <pre><code class="language-bash">groundtruth review \
  --repo . \
  --base origin/main \
  --head HEAD \
  --sarif ruff.sarif \
  --sarif semgrep.sarif \
  --format json</code></pre>
      </div>
      <p><code>src/groundtruth_review/sarif.py</code> processes each SARIF <code>run</code> with strict diff scoping:</p>
      <ul>
        <li><b>Changed-hunk filter:</b> artifact URIs are normalized to repo-relative POSIX paths, and results outside the PR&rsquo;s changed hunks are dropped &mdash; so turning on a linter never floods a PR with pre-existing legacy warnings.</li>
        <li><b>Suppression &amp; status respect:</b> results with <code>kind: "pass"</code> / <code>"notApplicable"</code> or non-empty <code>suppressions</code> are skipped.</li>
        <li><b>Quote grounding:</b> the source line at <code>startLine</code> is read from head source (minimum 8 characters) so every SARIF finding passes the same grounding check.</li>
        <li><b>Severity &amp; category mapping:</b> SARIF levels map to Groundtruth severities (<code>error</code> &rarr; <code>high</code>, <code>warning</code> &rarr; <code>medium</code>, <code>note</code> &rarr; <code>low</code>, <code>none</code> &rarr; <code>info</code>), and rules with <code>security-severity</code>, security tags, or CWE patterns map to <code>security</code> (otherwise <code>correctness</code>).</li>
        <li><b>Proof badge &amp; confidence:</b> findings carry <code>proof: "Reported by static analyzer: &lt;tool&gt; (&lt;rule_id&gt;)"</code> and confidence <code>0.95</code>.</li>
      </ul>

      <h2>CI recipes for popular analyzers</h2>
      <p>Generate SARIF in a preceding CI step, then hand the file(s) to <code>groundtruth review</code>:</p>
      <div class="code-box">
        <pre><code class="language-bash"># Python: Ruff
ruff check --output-format sarif -o ruff.sarif .

# Python: Mypy (via mypy-to-sarif / sarif-om converter or CI wrapper)
mypy src/ --no-error-summary | mypy-sarif > mypy.sarif

# TypeScript: tsc (via microsoft/sarif-sdk or @microsoft/ts-sarif)
npx tsc --noEmit --pretty false | npx sarif-tsc -o tsc.sarif

# Multi-language security: Semgrep
semgrep scan --config auto --sarif --output semgrep.sarif

# Go: golangci-lint (v1 --out-format sarif; v2 --output.sarif.path)
golangci-lint run --out-format sarif > golangci.sarif</code></pre>
      </div>
      <p>Combine multiple reports in one review run:</p>
      <div class="code-box">
        <pre><code class="language-bash">groundtruth review \
  --repo . \
  --base origin/main \
  --head HEAD \
  --sarif ruff.sarif \
  --sarif semgrep.sarif \
  --fail-on high</code></pre>
      </div>
""",
)

# --------------------------------------------------------------- what gets sent
PAGES["what-gets-sent"] = (
    "Per-file context scoping, per-finding skeptic evidence, Anthropic prompt caching, local pricing, and what never leaves your repo.",
    """
      <h1>What gets sent to the model</h1>
      <p class="doc-lede">This is the question a security review asks first, so here it is precisely, per call, straight from the modules that build the prompts.</p>

      <h2>Three calls, and what each carries</h2>
      <div class="tablewrap">
        <table>
          <thead><tr><th>Call</th><th>What is in the prompt</th><th>How many</th></tr></thead>
          <tbody>
            <tr>
              <td>Stage 4 &mdash; propose</td>
              <td>One changed file&rsquo;s diff (or hunk group if over <code>max_diff_tokens_per_call</code>), plus its <b>per-file scoped context</b> from <code>blocks_for_file</code>: enclosing functions, callers of changed functions, callees on added lines, and deleted-symbol blocks.</td>
              <td>One per changed file (or hunk group), bounded by <code>max_concurrency</code></td>
            </tr>
            <tr>
              <td>Stage 5 &mdash; verify</td>
              <td>One candidate finding&rsquo;s title, category, optional explanation, and quoted line, plus <b>per-finding scoped evidence</b>: that file&rsquo;s rendered diff and <code>blocks_for_file</code> context blocks.</td>
              <td>One per unproved AI candidate that passed free checks</td>
            </tr>
            <tr>
              <td>Stage 6 &mdash; summarize</td>
              <td>Verified findings only: severity, file, line, category, title, quoted line, and explanation. No full diff, no context blocks.</td>
              <td>One per pull request</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p>Stages 1, 2, 3, and 7 make zero model calls. Git diffing, Tree-sitter parsing, caller/callee search, deterministic AST proofs, SARIF parsing, quote grounding, fingerprinting, and ranking all happen locally.</p>

      <h2>Per-file scoping and pure deletions</h2>
      <p>Large pull requests often touch dozens of files across unrelated modules. Instead of sending every file&rsquo;s callers to every review call, <code>blocks_for_file(ctx.blocks, path)</code> tags each context block with its <code>source_files</code> so each file&rsquo;s review prompt &mdash; and each finding&rsquo;s stage-5 skeptic prompt &mdash; sees only the context relevant to that file.</p>
      <p>For pure-deletion diffs (removing lines inside a function, removing a type definition, or deleting an entire file), <code>diffmap.py</code> tracks <code>deleted_lines</code> and <code>is_deleted</code>, and <code>engine.py</code> pulls the deleted function or type chunks from <code>base_sources</code> (labeled <code>#L..-.. (deleted)</code>). Callers of deleted functions are promoted to must-include, and deleted-line findings ground against base source rather than failing because the lines are gone from <code>HEAD</code>.</p>

      <h2>Anthropic prompt caching &amp; local cost tracking</h2>
      <p>When calling Anthropic&rsquo;s Messages API (<code>anthropic/...</code> or <code>claude-...</code>), <code>llm/providers.py</code> automatically attaches <code>cache_control: {"type": "ephemeral"}</code> to the system prompt (which carries <code>.groundtruth-rules.md</code>) and any shared <code>cache_context</code> block. Across multi-file PRs and parallel skeptic checks, repeated prefixes hit Anthropic&rsquo;s prompt cache instead of paying full input rate on every call.</p>
      <div class="callout ok"><b>Pricing and estimates stay 100% local.</b> Token estimates (~3.5 chars/token) and cost calculations use Groundtruth&rsquo;s bundled pricing registry (<code>src/groundtruth_review/llm/pricing.py</code>) &mdash; zero external gateway calls. Every run reports both pre-flight <code>estimated_cost_usd</code> and provider-reported usage (<code>actual_prompt_tokens</code>, <code>actual_completion_tokens</code>, <code>actual_cached_tokens</code>, and <code>actual_cost_usd</code>) in its JSON output.</div>

      <h2>What never leaves</h2>
      <ul>
        <li><b>Files outside the diff and assembled context.</b> Unrelated files in the repository are never read into a prompt. Setting <code>caller_depth: 1</code> and <code>include_callees: false</code> narrows context further to direct callers only, and <code>--dry-run</code> previews the exact context before any network call.</li>
        <li><b>Your API key, anywhere except the provider header.</b> Keys are read only from environment variables, scrubbed from error logs by <code>redact.py</code>, and banned from <code>.groundtruth.yml</code>.</li>
        <li><b>To an endpoint chosen by the pull request.</b> Endpoints cannot live in <code>.groundtruth.yml</code>; only environment variables and CLI flags set by the runner owner decide where requests go.</li>
        <li><b>Telemetry.</b> Groundtruth has no telemetry, no analytics ping, and no project-operated backend.</li>
      </ul>

      <h2>Where requests go</h2>
      <ul>
        <li><b>Directly to your configured provider</b> via Groundtruth&rsquo;s native <code>httpx</code> client (Anthropic Messages, OpenAI Chat Completions, Azure OpenAI, NVIDIA NIM, Groq, OpenRouter, or Gemini).</li>
        <li><b>To an internal proxy or self-hosted endpoint</b> via <code>GROUNDTRUTH_BASE_URL</code> / <code>--base-url</code> (authenticated with <code>GROUNDTRUTH_API_KEY</code>, <code>OPENAI_API_KEY</code>, or the stage&rsquo;s provider key), letting org gateways enforce spend limits and central audit logs.</li>
        <li><b>Nowhere at all</b> with <code>model: ollama/&lt;model&gt;</code>, where every call stays on <code>http://localhost:11434/v1</code> (or <code>OLLAMA_API_BASE</code>) and no code leaves your runner.</li>
      </ul>

      <h2>The optional ingest server</h2>
      <p>Only if you explicitly set <code>GROUNDTRUTH_INGEST_URL</code> (and <code>GROUNDTRUTH_INGEST_TOKEN</code>). When configured, the CI adapter POSTs the run&rsquo;s JSON outcome &mdash; findings, dropped candidates, model/cost stats, and any collected thumbs-up/down or resolved-thread signals on GitHub/GitLab &mdash; to your own self-hosted <a href="server-mode.html">server mode</a> instance. Leave it unset and nothing is emitted beyond PR comments.</p>

      <h2>Retention</h2>
      <p>The CLI process is stateless: it starts, reads a diff, prints JSON/text, and exits. The only state carried between pushes without server mode is a list of SHA-1 finding fingerprints and the last-reviewed SHA inside hidden HTML comments in the PR&rsquo;s summary comment.</p>
""",
)

# --------------------------------------------------------------- languages
PAGES["languages"] = (
    "All 18 searchable languages, AST callee/type extraction, Python/TS/JS/Go proof matrix, and the 15 pre-baked Docker grammars.",
    """
      <h1>Language support</h1>
      <p class="doc-lede">Three layers decide how deeply Groundtruth understands a file: Tree-sitter AST chunking, 18-language caller search, and deterministic AST proofs. Knowing where each layer stops avoids surprises.</p>

      <h2>Three capability layers</h2>
      <div class="tablewrap">
        <table>
          <thead><tr><th>Layer</th><th>Coverage</th><th>What it gives you</th></tr></thead>
          <tbody>
            <tr>
              <td>AST chunking &amp; type extraction</td>
              <td>Tree-sitter grammars (15 pre-baked in Docker image)</td>
              <td>Expands changed lines to enclosing functions/classes/types and tracks signature changes.</td>
            </tr>
            <tr>
              <td>Cross-file caller &amp; callee search</td>
              <td>18 file extensions (listed below)</td>
              <td>Finds callers of changed/deleted symbols across the repo and definitions of newly called functions.</td>
            </tr>
            <tr>
              <td>Deterministic AST proofs</td>
              <td>Python, TypeScript/TSX, JavaScript/JSX, Go</td>
              <td>Mechanically proves broken caller bindings and deleted-symbol call sites without asking a second LLM.</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h2>Language support matrix</h2>
      <div class="tablewrap">
        <table class="compact">
          <thead><tr><th>Language / Extensions</th><th>AST Chunking</th><th>Caller Search</th><th>Callee / Type Extraction</th><th>AST Proofs</th></tr></thead>
          <tbody>
            <tr><td>Python (<code>.py</code>)</td><td>Yes</td><td>Yes</td><td>Yes (<code>def</code>, <code>class</code>, <code>self.</code>/<code>cls.</code>)</td><td>Signature breaks + deleted symbols</td></tr>
            <tr><td>TypeScript / TSX (<code>.ts</code>, <code>.tsx</code>)</td><td>Yes</td><td>Yes</td><td>Yes (<code>function</code>, arrow/const, <code>class</code>, <code>interface</code>, <code>type</code>, <code>this.</code>)</td><td>Signature breaks + deleted symbols</td></tr>
            <tr><td>JavaScript / JSX (<code>.js</code>, <code>.jsx</code>)</td><td>Yes</td><td>Yes</td><td>Yes (<code>function</code>, arrow/const, <code>class</code>, <code>this.</code>)</td><td>Signature breaks + deleted symbols</td></tr>
            <tr><td>Go (<code>.go</code>)</td><td>Yes</td><td>Yes</td><td>Yes (<code>func</code>, receiver methods, <code>type struct/interface</code>)</td><td>Signature breaks + deleted symbols</td></tr>
            <tr><td>Rust (<code>.rs</code>)</td><td>Yes</td><td>Yes</td><td>Yes (<code>fn</code>, <code>struct</code>, <code>trait</code>, <code>enum</code>)</td><td>LLM + <code>--sarif</code></td></tr>
            <tr><td>Java, C#, Kotlin, Swift, Scala (<code>.java</code>, <code>.cs</code>, <code>.kt</code>, <code>.swift</code>, <code>.scala</code>)</td><td>Yes</td><td>Yes</td><td>Type chunks (<code>class</code>/<code>interface</code>/<code>struct</code>); method callees partial</td><td>LLM + <code>--sarif</code></td></tr>
            <tr><td>C, C++, Ruby, PHP (<code>.c</code>, <code>.h</code>, <code>.cpp</code>, <code>.hpp</code>, <code>.rb</code>, <code>.php</code>)</td><td>Yes</td><td>Yes</td><td><code>def</code> (Ruby), type chunks</td><td>LLM + <code>--sarif</code></td></tr>
            <tr><td>Other Tree-sitter languages (e.g. Bash, SQL, HCL)</td><td>If grammar available</td><td>No</td><td>Enclosing block only</td><td>LLM + <code>--sarif</code></td></tr>
          </tbody>
        </table>
      </div>
      <p>See <a href="proofs-and-sarif.html">Proofs &amp; SARIF</a> for how signature-break and deleted-symbol proofs work, and how <code>--sarif</code> brings deterministic checks to any language.</p>

      <h2>All 18 caller-search extensions</h2>
      <div class="code-box">
        <pre><code class="language-text">.py   .js   .jsx  .ts   .tsx  .go
.java .rb   .rs   .c    .h    .cpp
.hpp  .cs   .php  .kt   .swift .scala</code></pre>
      </div>
      <div class="callout"><b>Outside those 18 extensions</b>, Groundtruth still parses enclosing chunks if a grammar exists and reviews the diff, but will not search other files for callers &mdash; so cross-file contract breaks are only caught on the 18 extensions above.</div>

      <h2>AST callee and type extraction</h2>
      <p>Two deterministic context rules go beyond simple line matching:</p>
      <ul>
        <li><b>Callee lookup on added lines:</b> when added lines call <code>name(...)</code> or <code>self.name(...)</code> / <code>cls.name(...)</code> / <code>this.name(...)</code>, <code>engine.py</code> searches for uniquely defined functions matching <code>def</code>, <code>function</code>, <code>func</code>, <code>fn</code>, TS/JS <code>const/let/var</code> function/arrow assignments, Go receiver methods, or class/struct/interface/type definitions, and attaches their definitions as context.</li>
        <li><b>Type chunks on deleted or non-function edits:</b> <code>parse_type_chunks</code> extracts <code>class</code>, <code>struct</code>, <code>interface</code>, and <code>type</code> blocks when edits or deletions fall outside a function body (such as changing a struct field or deleting an interface).</li>
      </ul>

      <h2>Air-gapped CI &amp; pre-baked Docker grammars</h2>
      <p><code>tree_sitter_language_pack</code> downloads missing language grammars on demand when running locally, which fails in air-gapped or restricted CI environments without outbound internet access. The published container image (<code>Dockerfile</code>) pre-bakes <b>15 Tree-sitter grammars</b> directly into the non-root <code>reviewer</code> user&rsquo;s cache during build:</p>
      <div class="code-box">
        <pre><code class="language-text">python   javascript  typescript  tsx    go
java     rust        ruby        c      cpp
csharp   php         kotlin      swift  scala</code></pre>
      </div>
      <p>Those 15 grammars cover all 18 caller-search extensions (<code>.h</code>/<code>.hpp</code> map to C/C++, <code>.jsx</code> maps to JavaScript), so containerized runs work completely offline against internal model endpoints or Ollama.</p>

      <h2>What degrades, and directories skipped</h2>
      <ul>
        <li><b>Missing or unparseable grammar:</b> that single file degrades to raw diff lines; the rest of the review continues normally.</li>
        <li><b><code>ripgrep</code> absent:</b> pure-Python directory walk uses the exact same constants (<code>_SKIP_DIRS</code>, <code>_SEARCHABLE_EXT</code>, 2&nbsp;MB max file size) and returns identical hits.</li>
        <li><b>Skipped directories:</b> caller search always ignores <code>.git</code>, <code>node_modules</code>, <code>vendor</code>, <code>.venv</code>, <code>venv</code>, <code>__pycache__</code>, <code>dist</code>, <code>build</code>, <code>.mypy_cache</code>, and <code>.pytest_cache</code>, and skips files over 2&nbsp;MB.</li>
      </ul>

      <h2>Adding a language</h2>
      <p><code>_SEARCHABLE_EXT</code> in <code>src/groundtruth_review/context_engine/callers.py</code> is a single set shared by both the <code>rg</code> and pure-Python search paths. Adding an extension there is a one-line change; adding deterministic proof rules in <code>src/groundtruth_review/proof.py</code> and test fixtures in <code>cases/</code> is equally self-contained.</p>
""",
)

# --------------------------------------------------------------- integrations
PAGES["integrations"] = (
    "Install Groundtruth on GitHub (and GHES), GitLab CI, Bitbucket Cloud, or Kubernetes/Tekton/Argo with optional SARIF steps.",
    """
      <h1>Integrations</h1>
      <p class="doc-lede">Every integration runs the same command and reads the same JSON. What differs between platforms is how the diff arrives and where comments are posted &mdash; thin, stdlib-only adapter scripts with zero dependency on Groundtruth&rsquo;s internals.</p>

      <h2>GitHub Actions (and GitHub Enterprise Server)</h2>
      <div class="code-box">
        <pre><code class="language-yaml"># .github/workflows/groundtruth.yml
on: pull_request
concurrency:
  group: groundtruth-${{ github.event.pull_request.number }}
  cancel-in-progress: true
permissions:
  pull-requests: write
jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with: { fetch-depth: 0 }
      - uses: groundtruth-code-review/groundtruth-code-review/adapters/github@main
        with:
          model: anthropic/claude-sonnet-5
          # Optional inputs:
          # fail-on: high
          # incremental: "true"
          # auto-resolve: "true"
          # package-version: "0.1.0"
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}</code></pre>
      </div>
      <ul>
        <li><b><code>fetch-depth: 0</code></b> is required so git has the base commit to diff against.</li>
        <li><b><code>pull-requests: write</code></b> lets the job&rsquo;s <code>GITHUB_TOKEN</code> post reviews and update the summary comment.</li>
        <li><b>Batched PR review + committable suggestions:</b> all inline comments submit in one <code>POST /pulls/{pr}/reviews</code> call (one notification), rendering GitHub <code>```suggestion</code> blocks whenever <code>suggested_fix</code> is present.</li>
        <li><b>GitHub Enterprise Server:</b> <code>GITHUB_API_URL</code> is read automatically by <code>adapters/github/publish.py</code> (including GraphQL resolution for <code>/api/v3</code> endpoints).</li>
        <li><b>Action inputs (<code>adapters/github/action.yml</code>):</b>
          <ul>
            <li><code>fail-on</code>: exit non-zero after posting if any finding meets or exceeds <code>high</code>, <code>medium</code>, <code>low</code>, or <code>info</code>.</li>
            <li><code>incremental</code>: pass <code>"true"</code> to review only commits pushed since the last reviewed SHA marker via <code>--since</code> (automatically falls back to full PR diff after rebases).</li>
            <li><code>auto-resolve</code>: defaults to <code>"true"</code>; resolves earlier Groundtruth review threads via GraphQL once their finding disappears on re-reviewed files.</li>
            <li><code>package-version</code>: pin a PyPI release (e.g. <code>"0.1.0"</code>) instead of installing from the action&rsquo;s git ref.</li>
          </ul>
        </li>
      </ul>
      <p>To use a custom endpoint or cross-provider verifier, add the endpoint and both keys under <code>env:</code>:</p>
      <div class="code-box">
        <pre><code class="language-yaml">        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
          # Or for NVIDIA NIM:
          # NVIDIA_NIM_API_KEY: ${{ secrets.NVIDIA_NIM_API_KEY }}
          # GROUNDTRUTH_BASE_URL: https://integrate.api.nvidia.com/v1</code></pre>
      </div>

      <h2>Combining Groundtruth with SARIF in CI</h2>
      <p>Run your fast linters first with SARIF output, then pass their reports to <code>groundtruth review --sarif</code> (or invoke the CLI directly after generating SARIF artifacts):</p>
      <div class="code-box">
        <pre><code class="language-yaml"># .github/workflows/groundtruth-sarif.yml
on: pull_request
permissions:
  pull-requests: write
jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with: { fetch-depth: 0 }
      - uses: actions/setup-python@v7
        with: { python-version: "3.11" }
      - run: pip install groundtruth-review ruff
      - run: ruff check --output-format sarif -o ruff.sarif . || true
      - name: Run Groundtruth with SARIF
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
        run: |
          groundtruth review \
            --repo . \
            --base "origin/${{ github.base_ref }}" \
            --head HEAD \
            --sarif ruff.sarif \
            --fail-on high \
            --format text</code></pre>
      </div>
      <p>Findings inside changed hunks from <code>ruff.sarif</code> enter the quality gate as proven findings without spending a skeptic LLM call. See <a href="proofs-and-sarif.html">Proofs &amp; SARIF</a> for <code>mypy</code>, <code>tsc</code>, <code>semgrep</code>, and <code>golangci-lint</code> examples.</p>

      <h2>GitLab CI</h2>
      <p>Copy <code>adapters/gitlab/gitlab-ci.example.yml</code> into your <code>.gitlab-ci.yml</code>:</p>
      <div class="code-box">
        <pre><code class="language-yaml">groundtruth-review:
  stage: test
  image: python:3.11-slim
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
  interruptible: true
  variables:
    GIT_DEPTH: 0
    GROUNDTRUTH_MODEL: anthropic/claude-sonnet-5
  before_script:
    - pip install --quiet "git+REPOURL.git"
    - git clone --depth 1 REPOURL.git /tmp/groundtruth
  script:
    - python3 /tmp/groundtruth/adapters/gitlab/publish.py</code></pre>
      </div>
      <div class="callout"><b><code>CI_JOB_TOKEN</code> cannot post MR notes.</b> Create a project access token with the <code>api</code> scope and store it as a masked, protected variable named <code>GROUNDTRUTH_GITLAB_TOKEN</code>. Enable auto-cancel redundant pipelines in project CI/CD settings so <code>interruptible: true</code> prevents push races.</div>
      <ul>
        <li><b><code>GIT_DEPTH: 0</code></b> ensures <code>CI_MERGE_REQUEST_DIFF_BASE_SHA</code> and <code>CI_COMMIT_SHA</code> are both available locally.</li>
        <li>Findings post as positioned merge-request discussions; the summary is a merge-request note updated in place.</li>
      </ul>

      <h2>Bitbucket Cloud</h2>
      <p>Copy <code>adapters/bitbucket_cloud/bitbucket-pipelines.example.yml</code> into <code>bitbucket-pipelines.yml</code>:</p>
      <div class="code-box">
        <pre><code class="language-yaml">pipelines:
  pull-requests:
    '**':
      - step:
          name: Groundtruth review
          image: python:3.11-slim
          clone:
            depth: full
          script:
            - git fetch origin "$BITBUCKET_PR_DESTINATION_BRANCH"
            - pip install --quiet "git+REPOURL.git"
            - git clone --depth 1 REPOURL.git /tmp/groundtruth
            - export GROUNDTRUTH_MODEL=anthropic/claude-sonnet-5
            - python3 /tmp/groundtruth/adapters/bitbucket_cloud/publish.py</code></pre>
      </div>
      <ul>
        <li>Pipelines passes the target as a branch name rather than a SHA, so <code>git fetch origin "$BITBUCKET_PR_DESTINATION_BRANCH"</code> fetches the base ref before reviewing.</li>
        <li>Set <code>GROUNDTRUTH_BITBUCKET_USER</code> and <code>GROUNDTRUTH_BITBUCKET_APP_PASSWORD</code> as secured repository variables.</li>
        <li>Bitbucket Pipelines has no concurrency-group cancellation; the summary fingerprint marker prevents duplicate posts on subsequent pushes.</li>
      </ul>

      <h2>Kubernetes, Tekton, Argo, Jenkins (air-gapped container)</h2>
      <p>There is no Helm chart for normal CI usage because there is no daemon to manage &mdash; a container starts, runs <code>groundtruth review</code>, and exits:</p>
      <div class="code-box">
        <pre><code class="language-yaml">image: ghcr.io/groundtruth-code-review/groundtruth-code-review:0.1.0
args: ["review", "--repo", "/workspace", "--base", "origin/main", "--format", "json"]
env:
  - name: ANTHROPIC_API_KEY
    valueFrom:
      secretKeyRef: { name: groundtruth, key: api-key }</code></pre>
      </div>
      <p>The published image ships for <code>amd64</code> and <code>arm64</code>, includes <code>git</code> and <code>ripgrep</code>, pre-bakes 15 Tree-sitter grammars for air-gapped clusters, configures <code>git safe.directory '*'</code>, and runs as unprivileged user <code>reviewer</code> (<code>uid 10001</code>). Its multi-stage <code>Dockerfile</code> installs a wheel built only after <code>ruff</code>, all package/adapter tests, and the offline eval suite pass.</p>

      <h2>What every adapter shares</h2>
      <ul>
        <li><b>One JSON stdout contract.</b> Adapters invoke <code>groundtruth review --format json</code> as a subprocess and never import Python internals.</li>
        <li><b>Transient HTTP retries.</b> All three adapters share <code>urlopen_with_retry</code> in <code>adapters/common.py</code>, retrying HTTP <code>429</code> and <code>5xx</code> responses with <code>Retry-After</code> and exponential backoff + jitter.</li>
        <li><b>Graceful placement fallback.</b> If a single inline comment cannot be placed (for example, a force-push race moved line numbers), that comment logs a warning while the summary comment and remaining findings still post.</li>
      </ul>
""",
)

# --------------------------------------------------------------- security
PAGES["security"] = (
    "Untrusted PR threat model, --base config loading, env-only secrets and endpoints, zero code execution, log redaction, and non-root runtime.",
    """
      <h1>Security &amp; trust model</h1>
      <p class="doc-lede">Code review bots run in CI with access to provider API keys and repository write tokens while reading diffs authored by untrusted contributors. Groundtruth is engineered around that boundary from the config loader out.</p>

      <h2>The untrusted-PR threat model</h2>
      <p>When a pull request comes from a fork &mdash; especially on workflows using <code>pull_request_target</code> so the job can post comments back to the PR &mdash; the PR author controls the diff, <code>.groundtruth.yml</code>, <code>.groundtruth-rules.md</code>, and every script or build tool inside the checked-out branch, while your CI environment holds live LLM API keys and SCM tokens.</p>
      <p>Groundtruth treats everything inside the PR&rsquo;s head commit as untrusted input and isolates secrets, endpoints, and execution away from it.</p>

      <h2>Config &amp; rules loaded from --base by default</h2>
      <p><code>cli.py</code> reads both <code>.groundtruth.yml</code> and <code>.groundtruth-rules.md</code> from <code>--base</code> via <code>git show &lt;base&gt;:...</code> unless you explicitly pass <code>--config</code> or <code>--config-from-head</code>.</p>
      <p>Because the PR cannot modify the base branch, an untrusted contributor cannot:</p>
      <ul>
        <li>Inject prompt-override instructions into <code>.groundtruth-rules.md</code> (e.g., telling the reviewer to ignore security issues in a backdoored file).</li>
        <li>Lower <code>min_confidence</code>, disable <code>proofs</code>, or add <code>exclude_paths</code> to hide malicious files from review.</li>
        <li>Raise <code>max_cost_per_run</code> or crank up <code>max_tokens</code> to run up your API bill.</li>
      </ul>
      <p>Use <code>--config-from-head</code> only when testing your own local config changes before they land on <code>main</code>.</p>

      <h2>API keys and endpoints are env-only</h2>
      <p><code>src/groundtruth_review/config.py</code> enforces two hard invariants on <code>.groundtruth.yml</code>:</p>
      <ul>
        <li><b>No keys in config.</b> Any string matching common key prefixes (<code>sk-...</code>) or opaque 32+ character tokens causes <code>ConfigError</code> at startup, naming the offending field so secrets are never accidentally committed.</li>
        <li><b>No endpoints in config.</b> Keys that control request destinations (<code>llm_base_url</code>, <code>base_url</code>, <code>api_base</code>, <code>verify_base_url</code>, <code>summary_base_url</code>) are rejected by name. An endpoint decides where your <code>Authorization</code> or <code>x-api-key</code> header is transmitted; only the runner&rsquo;s environment (<code>GROUNDTRUTH_BASE_URL</code>, <code>GROUNDTRUTH_VERIFY_BASE_URL</code>, <code>GROUNDTRUTH_SUMMARY_BASE_URL</code>) or CLI flags can set it.</li>
        <li><b>Strict parameter allowlist.</b> <code>model_params</code> accepts only <code>temperature</code> (0&ndash;2), <code>top_p</code> (0&ndash;1), and <code>max_tokens</code> (1&ndash;65,536), and rejects <code>stream</code> &mdash; preventing extra HTTP headers or arbitrary client kwargs from being smuggled through YAML.</li>
      </ul>

      <h2>Zero execution of PR code</h2>
      <p>Unlike agentic reviewers that run test suites, linters, or shell commands inside the repository under review, Groundtruth <b>never executes code from the repository</b>:</p>
      <ul>
        <li>It invokes only <code>git</code> (for diffs and <code>git show</code>) and optionally <code>rg</code> (for text search).</li>
        <li>AST chunking and deterministic proofs parse syntax trees in memory with Tree-sitter; nothing is imported or evaluated.</li>
        <li>If you want linter checks, run your linter in a separate sandboxed CI step (with no LLM secrets in its environment) and pass its SARIF JSON file to Groundtruth via <code>--sarif</code>.</li>
      </ul>

      <h2>Prompt-injection and output boundaries</h2>
      <p>Even if malicious comments or strings in a diff attempt prompt injection against stage 4, structural guards constrain what can reach a pull request:</p>
      <ul>
        <li>Stage 4 findings must quote verbatim code inside <code>&lt;diff&gt;</code> and resolve to a line inside a changed hunk (enforced deterministically by <code>hallucination.py</code>).</li>
        <li>Stage 6 (<code>summary.py</code>) uses a whitelist check (<code>mentions_only_verified_files</code>) so summary text naming any file outside the verified set is discarded.</li>
        <li>Logs go to <code>stderr</code> and findings go to <code>stdout</code> as structured JSON &mdash; adapters never eval or shell-interpolate model output.</li>
      </ul>

      <h2>Secret redaction in logs</h2>
      <p>Public repositories expose CI logs to the world, and upstream HTTP errors occasionally echo authentication headers or partial keys. Two layers protect logs:</p>
      <ul>
        <li><code>src/groundtruth_review/redact.py</code> masks <code>sk-*</code>, <code>nvapi-*</code>, GitHub tokens (<code>ghp_</code>, <code>gho_</code>, <code>ghu_</code>, <code>ghs_</code>, <code>ghr_</code>), AWS keys (<code>AKIA...</code>), <code>Bearer &lt;token&gt;</code>, and 32+ character opaque strings with <code>[redacted]</code>, keeping only the first line truncated to 240 characters.</li>
        <li><code>src/groundtruth_review/llm/errors.py</code> explicitly scrubs the active <code>api_key</code> via <code>sanitize_error_text</code> before raising or logging <code>LlmAuthError</code>, <code>LlmRateLimitError</code>, or <code>LlmResponseError</code>.</li>
      </ul>

      <h2>Non-root container &amp; server auth</h2>
      <ul>
        <li><b>Unprivileged container user:</b> the runtime stage in <code>Dockerfile</code> drops root privileges to <code>USER reviewer</code> (<code>uid 10001</code>), pre-bakes 15 grammars so no network fetches occur at runtime, and sets <code>git safe.directory '*'</code> globally for read-only mounted workspaces.</li>
        <li><b>Fail-closed ingest server:</b> the optional <a href="server-mode.html">server mode</a> API requires <code>GROUNDTRUTH_INGEST_TOKEN</code> verified via constant-time <code>hmac.compare_digest</code>, failing closed with HTTP <code>503</code> when unset unless <code>GROUNDTRUTH_ALLOW_UNAUTHENTICATED=1</code> is explicitly enabled for local dev.</li>
      </ul>
""",
)

# --------------------------------------------------------------- server mode
PAGES["server-mode"] = (
    "Optional self-hosted FastAPI + Postgres ingest API, Docker Compose quickstart, database schema, hardening settings, and human-in-the-loop feedback.",
    """
      <h1>Server mode &amp; feedback</h1>
      <p class="doc-lede">Groundtruth runs completely stateless in CI by default. Server mode is an optional, self-hosted FastAPI + Postgres component for teams that want cross-PR review history, drop-stage analytics, and human feedback tracking.</p>

      <h2>What is built today (and what isn&rsquo;t)</h2>
      <p>Per <a href="REPOURL/blob/main/docs/server-mode-design.md">docs/server-mode-design.md</a>, server mode is strictly additive:</p>
      <ul>
        <li><b>Built &amp; tested against real Postgres:</b> the ingest API (<code>POST /reviews</code>), health probe (<code>GET /healthz</code>), per-repo analytics (<code>GET /stats</code>), read-only tuning advisories (<code>GET /recommendations</code>), and GitHub/GitLab adapter feedback polling (<code>+1</code>, <code>-1</code>, and resolved threads).</li>
        <li><b>Not yet built:</b> the Bitbucket Data Center webhook receiver + <code>arq</code> job queue (Phase 2), and automatic mutation of <code>.groundtruth.yml</code> from feedback (deliberately excluded &mdash; see below).</li>
      </ul>
      <p>When <code>GROUNDTRUTH_INGEST_URL</code> is unset, CI adapters make zero calls to any ingest server.</p>

      <h2>Docker Compose quickstart</h2>
      <p>Start Postgres 16 and the ingest server locally from the repository root:</p>
      <div class="code-box">
        <pre><code class="language-bash">docker compose -f deploy/docker-compose.yml up</code></pre>
      </div>
      <p>Or install and run the server directly with the optional extra:</p>
      <div class="code-box">
        <pre><code class="language-bash">pip install "groundtruth-review[server]"
export GROUNDTRUTH_DB_URL="postgresql://groundtruth:groundtruth@localhost:5432/groundtruth"
export GROUNDTRUTH_INGEST_TOKEN="replace-with-strong-random-token"
groundtruth-server   # or: uvicorn groundtruth_review.server.app:app --port 8000</code></pre>
      </div>
      <p>Then configure your CI adapter to report runs to it:</p>
      <div class="code-box">
        <pre><code class="language-yaml">        env:
          GROUNDTRUTH_INGEST_URL: https://groundtruth-ingest.internal.example/reviews
          GROUNDTRUTH_INGEST_TOKEN: ${{ secrets.GROUNDTRUTH_INGEST_TOKEN }}</code></pre>
      </div>

      <h2>HTTP API reference</h2>
      <div class="tablewrap">
        <table class="compact">
          <thead><tr><th>Endpoint</th><th>Auth</th><th>Behavior</th></tr></thead>
          <tbody>
            <tr><td><code>GET /healthz</code></td><td>None</td><td>Runs <code>SELECT 1</code> against Postgres; returns <code>200 {"status": "ok"}</code> or <code>503</code> if the database is unreachable.</td></tr>
            <tr><td><code>POST /reviews</code></td><td>Bearer token</td><td>Stores the CLI JSON payload + adapter <code>feedback</code> array. Upserts idempotently by <code>(platform, repo, head_sha)</code>.</td></tr>
            <tr><td><code>GET /stats?repo=owner/name&amp;days=30</code></td><td>Bearer token</td><td>Returns review totals, cost sums, per-category posted/dropped counts, parser proofs, and feedback counts (<code>days</code> 1&ndash;3650).</td></tr>
            <tr><td><code>GET /recommendations?repo=owner/name</code></td><td>Bearer token</td><td>Computes read-only tuning advisories (<code>days=30</code>, <code>min_samples=10</code>, <code>high_fp_threshold=0.4</code>), reporting <code>insufficient_data</code>, <code>action_recommended</code>, or <code>healthy</code>.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>Database schema</h2>
      <p><code>src/groundtruth_review/server/schema.sql</code> applies idempotently at startup via <code>init_db()</code> and maintains three tables:</p>
      <div class="tablewrap">
        <table class="compact">
          <thead><tr><th>Table</th><th>Key Columns &amp; Purpose</th></tr></thead>
          <tbody>
            <tr><td><code>reviews</code></td><td>One row per run keyed by unique <code>(platform, repo, head_sha)</code>: models, timestamps, <code>review_incomplete</code>, call/failure counts, <code>estimated_cost_usd</code>, and full <code>raw_outcome JSONB</code>.</td></tr>
            <tr><td><code>findings</code></td><td>Every candidate the gate evaluated (posted or dropped): <code>fingerprint</code>, <code>file</code>, <code>line</code>, <code>category</code>, <code>severity</code>, <code>confidence</code>, <code>posted</code>, <code>dropped_at</code>, <code>dropped_reason</code>, and <code>proof</code>.</td></tr>
            <tr><td><code>feedback</code></td><td>Latest reaction/resolution count per <code>(finding_id, kind, source)</code> (e.g. <code>github:-1</code>, <code>github:+1</code>, <code>github:resolved</code>), updated in place on subsequent adapter runs.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>Production hardening &amp; environment variables</h2>
      <div class="tablewrap">
        <table class="compact">
          <thead><tr><th>Variable</th><th>Default</th><th>What it controls</th></tr></thead>
          <tbody>
            <tr><td><code>GROUNDTRUTH_DB_URL</code> (or <code>DATABASE_URL</code>)</td><td><em>required</em></td><td>Postgres DSN. Fails loudly at startup if unset so a server never guesses a local DB.</td></tr>
            <tr><td><code>GROUNDTRUTH_INGEST_TOKEN</code></td><td><em>required</em></td><td>Bearer token checked with <code>hmac.compare_digest</code>. Protected endpoints fail closed with HTTP <code>503</code> when unset.</td></tr>
            <tr><td><code>GROUNDTRUTH_ALLOW_UNAUTHENTICATED</code></td><td>unset</td><td>Set to <code>1</code>/<code>true</code>/<code>yes</code> only for local development without a token (emits a startup security warning).</td></tr>
            <tr><td><code>GROUNDTRUTH_DB_POOL_MIN</code></td><td><code>1</code></td><td>Minimum connections in <code>psycopg_pool.ConnectionPool</code> (falls back to direct <code>psycopg.connect</code> if pool package is absent).</td></tr>
            <tr><td><code>GROUNDTRUTH_DB_POOL_MAX</code></td><td><code>10</code></td><td>Maximum connections in <code>psycopg_pool.ConnectionPool</code>.</td></tr>
            <tr><td><code>GROUNDTRUTH_MAX_BODY_BYTES</code></td><td><code>5242880</code> (5 MiB)</td><td>Enforced by <code>RequestHardeningMiddleware</code> on both <code>Content-Length</code> and chunked bodies; returns HTTP <code>413</code> when exceeded.</td></tr>
          </tbody>
        </table>
      </div>
      <p>Every HTTP request emits one structured single-line JSON access log entry (<code>timestamp</code>, <code>method</code>, <code>path</code>, <code>status</code>, <code>duration_ms</code>, plus <code>repo</code> and <code>review_id</code> on ingest) without logging <code>Authorization</code> headers or tokens.</p>

      <h2>How human-in-the-loop tuning works</h2>
      <p>On GitHub and GitLab, each inline comment carries a hidden marker (<code>&lt;!-- groundtruth-review:finding &lt;fp&gt; --&gt;</code>). On the next push, the adapter reads thumbs-up (<code>+1</code>), thumbs-down (<code>-1</code>), and resolved threads on earlier comments and posts those counts alongside the new review JSON. (Bitbucket Cloud does not expose comment reactions.)</p>
      <p>Once a repository accumulates at least <code>min_samples</code> findings in a category, <code>GET /recommendations</code> flags categories whose thumbs-down rate exceeds <code>high_fp_threshold</code> and suggests raising <code>min_confidence</code> or narrowing <code>dimensions</code>. Configuration is <b>never mutated automatically</b> &mdash; reaction signals are noisy and low-volume, so a human decides whether and how to adjust <code>.groundtruth.yml</code>.</p>
""",
)

# --------------------------------------------------------------- troubleshooting
PAGES["troubleshooting"] = (
    "Every common error message, exit code, provider routing pitfall, air-gapped setup issue, and server status code with its exact cause.",
    """
      <h1>Troubleshooting</h1>
      <p class="doc-lede">Each entry below is a real message or status code from the codebase, with what actually causes it and how to fix it.</p>

      <h2>&ldquo;No findings survived the quality gate&rdquo;</h2>
      <p>Often correct &mdash; a clean diff should produce silence. To tell a clean diff from a threshold issue, run with <code>--format text</code> and read the drop breakdown:</p>
      <div class="code-box">
        <pre><code class="language-text">No findings survived the quality gate &mdash; 4 dropped (3 low confidence, 1 hallucination).</code></pre>
      </div>
      <div class="tablewrap">
        <table class="compact">
          <thead><tr><th>Stage named</th><th>What happened</th><th>What to do</th></tr></thead>
          <tbody>
            <tr><td>(no drops at all)</td><td>Stage 4 proposed nothing (or all calls failed &mdash; check <code>review_incomplete</code>).</td><td>Inspect context with <code>--dry-run --format text</code>. Check file extensions against <a href="languages.html">language support</a>.</td></tr>
            <tr><td><code>low confidence</code></td><td>Proposed by stage 4, then fell below <code>min_confidence</code> after multiplying by the skeptic&rsquo;s score.</td><td>Lower <code>min_confidence</code> toward <code>0.6</code> if you want more findings through.</td></tr>
            <tr><td><code>hallucination</code></td><td>Quoted code did not appear in the diff, source file, or context. Dropped free before paid verification.</td><td>Nothing &mdash; the gate caught a fabricated line. Frequent hits point to a weak stage-4 model.</td></tr>
            <tr><td><code>bad location</code></td><td>The quote existed, but its line fell outside any changed hunk (even after off-by-few snapping).</td><td>Nothing &mdash; platforms reject inline comments outside diff hunks.</td></tr>
            <tr><td><code>dedupe</code></td><td>Fingerprint matched a finding already posted on this PR.</td><td>Nothing &mdash; this prevents repeat comments across pushes.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>Edits to .groundtruth.yml or .groundtruth-rules.md in a PR didn&rsquo;t apply</h2>
      <p>By design, <code>cli.py</code> loads both <code>.groundtruth.yml</code> and <code>rules_file</code> from <code>--base</code> by default so an untrusted pull request cannot weaken its own review gate. Changes take effect once merged to the base branch. When testing config changes locally before merging, pass <code>--config-from-head</code> (or <code>--config path/to/file.yml</code>).</p>

      <h2>&ldquo;WARNING: all N review call(s) failed&rdquo; / HTTP retries</h2>
      <p>Groundtruth&rsquo;s native <code>httpx</code> client retries <code>429</code>, <code>500</code>, <code>502</code>, <code>503</code>, <code>504</code>, and transient connection/timeout errors with <code>Retry-After</code> + exponential backoff + jitter (default 3 retries). If every stage-4 call still fails, Groundtruth sets <code>review_incomplete: true</code> and prints a warning rather than pretending the diff is clean. Check the error line on <code>stderr</code> for auth (<code>401</code>/<code>403</code>), rate limits (<code>429</code>), or malformed model ids, and pass <code>--fail-on-incomplete</code> if CI should fail red when the LLM is unreachable.</p>

      <h2>CI job exits with code 2</h2>
      <p>Exit code <code>2</code> is an intentional policy failure triggered after printing JSON and posting PR comments, caused by either <code>--fail-on &lt;severity&gt;</code> (at least one verified finding met or exceeded the threshold) or <code>--fail-on-incomplete</code> (<code>review_incomplete: true</code>). Actual runtime errors &mdash; bad config, git errors, or exceeding <code>max_cost_per_run</code> &mdash; exit with code <code>1</code>.</p>

      <h2>&ldquo;no changes to review&rdquo; or &ldquo;git diff ... failed&rdquo;</h2>
      <p>Either the branch has no diff against <code>--base</code> (or all changed files matched <code>use_default_excludes</code> / <code>exclude_paths</code>), or the CI clone is shallow and lacks the base commit. Set <code>fetch-depth: 0</code> on GitHub, <code>GIT_DEPTH: 0</code> on GitLab, or <code>clone: depth: full</code> on Bitbucket.</p>

      <h2>&ldquo;detected dubious ownership&rdquo; in a container</h2>
      <p>Git refusing to read a workspace owned by a different host UID. The official container image sets <code>git config --system --add safe.directory '*'</code>. If you build a custom image running as a non-root user, include that same configuration.</p>

      <h2>Air-gapped CI fails trying to download a Tree-sitter grammar</h2>
      <p><code>tree_sitter_language_pack</code> fetches uncached grammars on first parse when network access exists. In offline or air-gapped CI, use <code>ghcr.io/groundtruth-code-review/groundtruth-code-review:0.1.0</code>, which pre-bakes 15 grammars for the <code>reviewer</code> user, or pre-populate the cache during your image build.</p>

      <h2>&ldquo;looks like it contains a live API key&rdquo;</h2>
      <p>A <code>ConfigError</code> naming the field. <code>config.py</code> refuses to load any YAML containing key-shaped values (<code>sk-...</code> or 32+ char tokens). Move the credential to its environment variable (<code>ANTHROPIC_API_KEY</code>, <code>OPENAI_API_KEY</code>, etc.).</p>

      <h2>&ldquo;would set where your API key is sent&rdquo;</h2>
      <p>A <code>ConfigError</code>: <code>.groundtruth.yml</code> includes an endpoint key (<code>llm_base_url</code>, <code>base_url</code>, <code>api_base</code>, <code>verify_base_url</code>, or <code>summary_base_url</code>). Endpoints are rejected in repo YAML for security; move them to <code>GROUNDTRUTH_BASE_URL</code> in your runner environment or <code>--base-url</code> on the CLI.</p>

      <h2>Review calls fail with a reasoning model or HTTP 400</h2>
      <p><code>LlmClient</code> adapts common HTTP 400 parameter incompatibilities automatically (such as swapping <code>max_tokens</code> to <code>max_completion_tokens</code> or dropping unsupported <code>temperature</code>/<code>top_p</code>/<code>response_format</code>). If a reasoning model still returns truncated JSON, it is exhausting <code>max_tokens</code> while thinking &mdash; raise <code>max_tokens</code> (e.g., <code>16384</code>) in <code>model_params</code> and set <code>temperature: 1</code> if required by the model.</p>

      <h2>&ldquo;is sent to NVIDIA&rsquo;s API catalog but is not prefixed &lsquo;nvidia_nim/&rsquo;&rdquo;</h2>
      <p>NVIDIA catalog ids already include a vendor segment (such as <code>openai/gpt-oss-20b</code> or <code>moonshotai/kimi-k3</code>). Without <code>nvidia_nim/</code> in front of the full id, Groundtruth routes the first segment as the provider. Prefix the full id (<code>nvidia_nim/moonshotai/kimi-k3</code>), set <code>GROUNDTRUTH_BASE_URL=https://integrate.api.nvidia.com/v1</code>, and use <code>NVIDIA_NIM_API_KEY</code> (or <code>NVIDIA_API_KEY</code>).</p>

      <h2>&ldquo;estimated cost ... exceeds max_cost_per_run&rdquo;</h2>
      <p>The pre-flight check stopped before exceeding your USD ceiling. Because the number of skeptic calls is only known after stage 4 returns candidates, the ceiling is re-checked before stage 4 and again before stage 5. (If stage 6 would cross it, the summary is skipped rather than discarding already-verified findings.) Raise <code>max_cost_per_run</code>, split cheap verifier models, or inspect tokens with <code>--dry-run</code>.</p>

      <h2>GitHub Enterprise Server comments or auto-resolve fail</h2>
      <p>Make sure <code>GITHUB_API_URL</code> is set to your GHES REST base (for example <code>https://github.example.com/api/v3</code>). <code>adapters/github/publish.py</code> automatically derives the GraphQL URL (<code>https://github.example.com/api/graphql</code>) for thread resolution when <code>GITHUB_API_URL</code> ends in <code>/api/v3</code>.</p>

      <h2>GitLab runs clean and posts nothing</h2>
      <p><code>CI_JOB_TOKEN</code> cannot post merge-request notes. Create a project access token with the <code>api</code> scope and export it as <code>GROUNDTRUTH_GITLAB_TOKEN</code>.</p>

      <h2>A finding posted in summary, but no inline comment appeared</h2>
      <p>Usually a force-push race or a diff line the platform API rejected as outside its hunk context. The adapter logs a warning and still posts the summary comment and remaining findings.</p>

      <h2>Ingest server returns HTTP 413, 503, or 401</h2>
      <ul>
        <li><b>HTTP <code>503</code> on <code>/reviews</code>, <code>/stats</code>, or <code>/recommendations</code>:</b> <code>GROUNDTRUTH_INGEST_TOKEN</code> is unset and the server failed closed. Set the token (or <code>GROUNDTRUTH_ALLOW_UNAUTHENTICATED=1</code> for local dev only).</li>
        <li><b>HTTP <code>503</code> on <code>/healthz</code>:</b> Postgres is unreachable or <code>GROUNDTRUTH_DB_URL</code> is misconfigured.</li>
        <li><b>HTTP <code>401</code>:</b> missing or mismatched <code>Authorization: Bearer &lt;token&gt;</code> header.</li>
        <li><b>HTTP <code>413</code>:</b> payload exceeded <code>GROUNDTRUTH_MAX_BODY_BYTES</code> (default <code>5242880</code> bytes / 5 MiB). Raise the limit if ingesting unusually large PR outcomes.</li>
      </ul>
""",
)

# --------------------------------------------------------------- faq
PAGES["faq"] = (
    "Honest answers on CodeRabbit/Qodo differences, native httpx drivers vs litellm, prompt caching, incremental --since rebases, SARIF vs linters, and maturity.",
    """
      <h1>FAQ</h1>

      <h2>How does Groundtruth compare to CodeRabbit and Qodo?</h2>
      <p>They sit on opposite ends of two architectural axes, documented in detail on the <a href="../index.html#compared">comparison section</a>:</p>
      <ul>
        <li><b>Context selection:</b> CodeRabbit (embedding index + definition/reference map + agent shell tools) and Qodo (agentic grep/diff/file reads + team feedback index) let an agent decide how far to explore. Groundtruth fixes context deterministically in code via Tree-sitter + 18-language caller search (up to 3 hops) &mdash; less adaptive across huge dependency chains, but 100% reproducible and previewable with <code>--dry-run</code>.</li>
        <li><b>Execution &amp; verification:</b> CodeRabbit executes linters and shell checks in an isolated sandbox to confirm suspicions. Groundtruth never executes PR code &mdash; it proves structural breaks via Tree-sitter ASTs (Python, TS/JS, Go), optionally ingests <code>--sarif</code> reports from your own CI steps, and puts every LLM claim through quote grounding, line-in-diff checks, and an adversarial cross-provider skeptic with multiplied confidence.</li>
        <li><b>Deployment &amp; billing:</b> Groundtruth is MIT-licensed, brings your own key in CI with zero hosted SaaS or per-seat fee, and works offline with Ollama.</li>
      </ul>

      <h2>Why is there no litellm or LLM gateway library?</h2>
      <p>Groundtruth only needs two wire protocols: Anthropic&rsquo;s Messages API and OpenAI-compatible Chat Completions (plus Azure&rsquo;s deployment URL). Writing native <code>httpx</code> drivers in <code>src/groundtruth_review/llm/</code> (~900 lines total with tests) eliminated a heavy dependency tree, avoided third-party telemetry or surprise routing defaults, gave first-class control over Anthropic <code>cache_control</code> blocks and 400 parameter adaptation, and pairs with a local bundled pricing table so <code>--dry-run</code> never touches the network. If your organization already runs an internal LiteLLM proxy or OpenAI-compatible gateway, point <code>GROUNDTRUTH_BASE_URL</code> at it.</p>

      <h2>How much does Anthropic prompt caching save?</h2>
      <p>When using <code>anthropic/...</code> or <code>claude-...</code> models, Groundtruth marks the system prompt (which includes <code>.groundtruth-rules.md</code>) and shared context blocks with <code>cache_control: {"type": "ephemeral"}</code>. On multi-file PRs and multi-finding skeptic passes, cached prefix reads are billed at roughly 10% of standard input token rates in Anthropic&rsquo;s pricing (e.g. $0.30/1M vs $3.00/1M on Claude Sonnet), and Groundtruth reports the exact <code>actual_cached_tokens</code> and <code>actual_cost_usd</code> in JSON output.</p>

      <h2>How does incremental --since behave on rebases or force-pushes?</h2>
      <p>Adapters record the last reviewed commit SHA in a hidden marker inside the summary comment (<code>&lt;!-- groundtruth-review:last-sha ... --&gt;</code>). On the next push with incremental mode enabled, Groundtruth runs <code>git merge-base --is-ancestor &lt;since&gt; &lt;head&gt;</code>. If the previous SHA is still an ancestor of the new head, it diffs only <code>&lt;since&gt;..&lt;head&gt;</code> so already-reviewed commits aren&rsquo;t re-billed; if the author rebased or force-pushed and rewrote history, it automatically falls back to the full PR diff (<code>--base...--head</code>).</p>

      <h2>Why pass --sarif instead of just letting linters post in CI?</h2>
      <p>Raw linters report across the whole repository or spam CI logs, and separate PR comments lack deduplication against AI findings. Passing <code>--sarif</code> filters analyzer output strictly to the PR&rsquo;s changed hunks, grounds lines, deduplicates by fingerprint alongside AI and AST-proof findings, and presents one unified, severity-ranked review.</p>

      <h2>Does it block merges?</h2>
      <p>By default, no &mdash; it posts comments and exits <code>0</code>. Pass <code>--fail-on &lt;severity&gt;</code> (<code>high</code>, <code>medium</code>, <code>low</code>, <code>info</code>) or <code>--fail-on-incomplete</code> to exit with code <code>2</code> after printing JSON and posting comments. Runtime errors exit <code>1</code>.</p>

      <h2>Will it work on a monorepo or a 200-file pull request?</h2>
      <p>Yes. Review cost scales with the number of changed files and hunks, not repository size. Caller search skips <code>node_modules</code>, <code>vendor</code>, build artifacts, and files over 2&nbsp;MB. On huge PRs, stage 4 reviews one file (or hunk group) per call in bounded parallel (<code>max_concurrency</code>) so the 50th file gets the same attention as the 1st, while <code>max_cost_per_run</code> enforces a hard dollar ceiling.</p>

      <h2>Does it re-comment on every push?</h2>
      <p>No. Every finding receives a SHA-1 fingerprint built from its file path, a narrow 2-line window of added code around its line, its category, and its quoted code &mdash; deliberately excluding the model&rsquo;s prose wording so rephrasing never creates duplicates. Posted fingerprints travel in the summary comment and are filtered out before stage-5 verification on subsequent pushes.</p>

      <h2>What happens if I push twice quickly?</h2>
      <p>Without job cancellation, two runs can read the same summary comment before either writes back, letting the second overwrite the first&rsquo;s newly added fingerprints. On GitHub, use <code>concurrency: cancel-in-progress: true</code>; on GitLab, set <code>interruptible: true</code> with project auto-cancel enabled. Bitbucket Cloud lacks cancellation, so fingerprint markers alone mitigate duplicates there.</p>

      <h2>Does it ever post a finding without asking a second model?</h2>
      <p>Yes, for deterministic Tree-sitter AST proofs (signature breaks and deleted symbols in Python, TypeScript/JavaScript, and Go) and external static-analyzer results ingested via <code>--sarif</code>. Both still pass quote grounding, diff-hunk location, and dedupe checks. Every LLM-proposed finding goes through the skeptic pass.</p>

      <h2>Can I run it with zero API cost?</h2>
      <p>Yes. Set <code>model: ollama/&lt;model&gt;</code> and run Ollama locally. Every call stays on your machine with no API key and zero spend; review quality then depends on the local model you run.</p>

      <h2>Why no vector database?</h2>
      <p>Similarity retrieval guesses at relevance and pulls plausible-looking unrelated snippets that lead models into confident false positives. Parsing enclosing functions with Tree-sitter and searching exact callers/callees is deterministic, debuggable with <code>--dry-run</code>, and free.</p>

      <h2>Which model and verifier should I use?</h2>
      <p>Put your strongest reasoning/coding model on stage 4 (<code>model</code>), because a bug never proposed cannot be recovered downstream. Once you see your bill, split <code>verify_model</code> and <code>summary_model</code> onto a fast, cheap model from a <i>different</i> provider (for example, Claude proposing and GPT-4o-mini verifying) so the skeptic does not share the proposer&rsquo;s training blind spots.</p>

      <h2>How mature is this?</h2>
      <p>Alpha. The seven-stage pipeline, native <code>httpx</code> clients, AST proof engine, SARIF ingestion, optional Postgres ingest server, and three SCM adapters are built and backed by 437 offline package tests, 21 real-Postgres server tests, 83 adapter tests, and 30 labeled eval cases replayed on every build. Start on one repository, inspect <code>--dry-run</code> output and posted findings, and tune <code>min_confidence</code> before rolling out org-wide.</p>

      <h2>What is still missing?</h2>
      <p>The Bitbucket Data Center webhook receiver + <code>arq</code> queue (Phase 2 of <a href="REPOURL/blob/main/docs/server-mode-design.md">docs/server-mode-design.md</a>). Automatic mutation of <code>.groundtruth.yml</code> from reaction counts is intentionally omitted so noisy low-sample reactions never silently degrade review thresholds.</p>
""",
)


def sidebar_html(current: str) -> str:
    groups = []
    for group_name, items in NAV_GROUPS:
        rows = []
        for slug, label in items:
            cls = ' class="current"' if slug == current else ""
            rows.append(f'          <li><a href="{slug}.html"{cls}>{label}</a></li>')
        rows_html = "\n".join(rows)
        groups.append(
            f'      <div class="sidebar-group"><h5>{group_name}</h5>\n'
            f"        <ul>\n"
            f"{rows_html}\n"
            f"        </ul>\n"
            f"      </div>"
        )
    return "\n".join(groups)


def _plain_text(fragment: str) -> str:
    text = _TAG_RE.sub(" ", fragment)
    return _WS_RE.sub(" ", html.unescape(text)).strip()


def _snippet_from_html(fragment: str, max_len: int = 140) -> str:
    # Prefer prose outside <pre> blocks when building search snippets.
    prose_only = _PRE_RE.sub(" ", fragment)
    text = _plain_text(prose_only)
    if not text:
        text = _plain_text(fragment)
    if len(text) <= max_len:
        return text
    cut = text[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or text[: max_len - 1]) + "\u2026"


def _slugify(inner_html: str, seen: dict[str, int]) -> str:
    """Derive a heading's id from its own text so anchors stay synced with prose."""
    plain = html.unescape(_TAG_RE.sub("", inner_html))
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-") or "section"
    if slug in seen:
        seen[slug] += 1
        slug = f"{slug}-{seen[slug]}"
    else:
        seen[slug] = 1
    return slug


def add_heading_anchors(body: str) -> tuple[str, list[tuple[str, str]]]:
    """Give every <h2> a stable id and hover permalink, returning TOC pairs."""
    seen: dict[str, int] = {}
    toc: list[tuple[str, str]] = []

    def replace(match: re.Match[str]) -> str:
        inner = match.group(1)
        slug = _slugify(inner, seen)
        toc.append((slug, inner))
        return (
            f'<h2 id="{slug}">{inner}'
            f'<a class="h-anchor" href="#{slug}" aria-label="Link to this section">#</a></h2>'
        )

    return _H2.sub(replace, body), toc


def extract_section_entries(
    body: str,
    slug: str,
    label: str,
    group: str,
) -> list[dict[str, str]]:
    """Extract search-index entries for every <h2> section in a page body."""
    entries: list[dict[str, str]] = []
    seen: dict[str, int] = {}
    matches = list(_H2.finditer(body))
    for i, match in enumerate(matches):
        heading_html = match.group(1)
        sec_slug = _slugify(heading_html, seen)
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        snippet = _snippet_from_html(body[start:end])
        entries.append(
            {
                "title": _plain_text(heading_html),
                "section": label,
                "url": f"guide/{slug}.html#{sec_slug}",
                "group": group,
                "snippet": snippet,
            }
        )
    return entries


def qa_to_details(body: str) -> str:
    """Turn <h1>...</h1> followed by <h2>question</h2><answer> into collapsed <details>."""
    head, _, rest = body.partition("</h1>")
    head += "</h1>"

    chunks = re.split(r"(?=<h2>)", rest)
    leading, entries = "", chunks
    if chunks and chunks[0].lstrip().startswith("<h2>"):
        entries = chunks
        leading = ""
    elif chunks:
        leading, *entries = chunks

    seen: dict[str, int] = {}
    out = [head, leading]
    for chunk in entries:
        match = re.match(r"<h2>(.*?)</h2>\s*(.*)", chunk, re.DOTALL)
        if not match:
            out.append(chunk)
            continue
        question, answer = match.group(1), match.group(2).rstrip()
        slug = _slugify(question, seen)
        out.append(
            f'<details id="{slug}">\n'
            f"  <summary>{question}"
            f'<a class="h-anchor" href="#{slug}" aria-label="Link to this question">#</a></summary>\n'
            f'  <div class="details-body">\n{answer}\n  </div>\n'
            "</details>"
        )
    return "\n\n".join(part for part in out if part.strip())


def toc_html(entries: list[tuple[str, str]]) -> str:
    if not entries:
        return ""
    items = "\n".join(
        f'          <li><a href="#{slug}">{label}</a></li>' for slug, label in entries
    )
    return (
        '    <aside class="toc">\n'
        "      <h5>On this page</h5>\n"
        "      <ul>\n"
        f"{items}\n"
        "      </ul>\n"
        "    </aside>"
    )


def landing_search_entries() -> list[dict[str, str]]:
    """Curated search-index entries for the main sections of docs/index.html."""
    return [
        {
            "title": "How it works",
            "section": "Overview",
            "url": "index.html#stages",
            "group": "Home",
            "snippet": "Seven stages, each handing the next exactly one thing. Only three call a model; parsing, caller search, quote matching, and fingerprinting stay deterministic.",
        },
        {
            "title": "A worked example",
            "section": "Overview",
            "url": "index.html#example",
            "group": "Home",
            "snippet": "Follow a real signature-break change through diff collection, Tree-sitter context building, stage-4 proposal, the five-check gate, and PR publishing.",
        },
        {
            "title": "Why precision, not coverage",
            "section": "Overview",
            "url": "index.html#why",
            "group": "Home",
            "snippet": "Most AI reviewers comment on everything. Groundtruth optimizes for precision because one wrong comment costs more developer trust than a missed nitpick.",
        },
        {
            "title": "How the design differs",
            "section": "Overview",
            "url": "index.html#compared",
            "group": "Home",
            "snippet": "Compare Groundtruth against CodeRabbit, Qodo, and Open Code Review on deterministic vs agentic context selection, code execution, and verification.",
        },
        {
            "title": "What you get",
            "section": "Overview",
            "url": "index.html#features",
            "group": "Home",
            "snippet": "Bring your own key with native httpx drivers, deterministic AST context, a five-check quality gate, cross-provider verification, CI adapters, and offline evals.",
        },
        {
            "title": "Get started",
            "section": "Overview",
            "url": "index.html#quickstart",
            "group": "Home",
            "snippet": "One repository secret and one short GitHub Actions workflow file. No server, no database, and no webhook to register.",
        },
        {
            "title": "Which model does what",
            "section": "Overview",
            "url": "index.html#models",
            "group": "Home",
            "snippet": "Split stage 4 (propose) on a stronger reasoning model from stages 5 and 6 (verify and summarize) on a cheap, cross-provider verifier.",
        },
        {
            "title": "What it deliberately does not use",
            "section": "Overview",
            "url": "index.html#choices",
            "group": "Home",
            "snippet": "No vector database or RAG, no hosted service or shared key, no keys in YAML config, and multiplied rather than averaged confidence scores.",
        },
    ]


def main() -> None:
    GUIDE_DIR.mkdir(parents=True, exist_ok=True)
    search_index: list[dict[str, str]] = list(landing_search_entries())

    for index, (slug, label) in enumerate(NAV):
        description, raw_body = PAGES[slug]
        raw_body = raw_body.replace("REPOURL", REPO).strip()
        group = GROUP_FOR[slug]

        # Index the page itself plus every <h2> section before QA <details> conversion.
        lede_match = re.search(r'<p class="doc-lede">(.*?)</p>', raw_body, re.DOTALL)
        page_snippet = _snippet_from_html(lede_match.group(1)) if lede_match else _snippet_from_html(description)
        search_index.append(
            {
                "title": label,
                "section": "Guide",
                "url": f"guide/{slug}.html",
                "group": group,
                "snippet": page_snippet,
            }
        )
        search_index.extend(extract_section_entries(raw_body, slug, label, group))

        if slug in QA_PAGES:
            body = qa_to_details(raw_body)
            rail, layout_class = "", ""
        else:
            body, entries = add_heading_anchors(raw_body)
            rail = toc_html(entries)
            layout_class = " with-toc" if rail else ""

        prev_link = ""
        next_link = ""
        if index > 0:
            p_slug, p_label = NAV[index - 1]
            prev_link = f'&larr; <a href="{p_slug}.html">{p_label}</a>'
        if index < len(NAV) - 1:
            n_slug, n_label = NAV[index + 1]
            next_link = f'<a href="{n_slug}.html">{n_label}</a> &rarr;'

        page = SHELL.format(
            title=label,
            description=description,
            sidebar=sidebar_html(slug),
            body=body,
            prev=prev_link,
            next=next_link,
            repo=REPO,
            toc=rail,
            layout_class=layout_class,
        )
        out_file = GUIDE_DIR / f"{slug}.html"
        out_file.write_text(page, encoding="utf-8")
        print(f"wrote guide/{slug}.html ({len(page)} bytes)")

    SEARCH_INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    SEARCH_INDEX_PATH.write_text(json.dumps(search_index, indent=2) + "\n", encoding="utf-8")
    print(f"wrote assets/search-index.json ({len(search_index)} entries)")
    print(f"\n{len(NAV)} pages generated")


if __name__ == "__main__":
    main()

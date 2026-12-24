window.GROUNDTRUTH_SEARCH_INDEX = [
  {
    "title": "Product demo video",
    "section": "Overview",
    "url": "index.html#demo",
    "group": "Home",
    "snippet": "Watch a pull request written by Gemini Helium, reviewed by Claude Opus 5.6 and checked by Groundtruth."
  },
  {
    "title": "How it works",
    "section": "Overview",
    "url": "index.html#stages",
    "group": "Home",
    "snippet": "Trace the seven stages from a pull request to a verified comment."
  },
  {
    "title": "Confidence simulator",
    "section": "Overview",
    "url": "index.html#why",
    "group": "Home",
    "snippet": "Adjust proposer and skeptic confidence to see which findings clear min_confidence."
  },
  {
    "title": "Compare review approaches",
    "section": "Overview",
    "url": "index.html#compared",
    "group": "Home",
    "snippet": "How Groundtruth, CodeRabbit, Qodo and Open Code Review select context and check claims."
  },
  {
    "title": "Explore the guides",
    "section": "Overview",
    "url": "index.html#features",
    "group": "Home",
    "snippet": "Find guides for proofs, languages, privacy, server mode and troubleshooting."
  },
  {
    "title": "Local dry run",
    "section": "Overview",
    "url": "index.html#quickstart",
    "group": "Home",
    "snippet": "Review a branch with --dry-run before connecting a provider or CI."
  },
  {
    "title": "Model selection",
    "section": "Overview",
    "url": "index.html#models",
    "group": "Home",
    "snippet": "Choose a provider and split proposal, verification and summary calls."
  },
  {
    "title": "Deployment choices",
    "section": "Overview",
    "url": "index.html#choices",
    "group": "Home",
    "snippet": "Run inside CI without a hosted service or vector database."
  },
  {
    "title": "Getting started",
    "section": "Guide",
    "url": "guide/getting-started.html",
    "group": "Start",
    "snippet": "Start with a local dry run. You’ll see a cost estimate for your branch before you connect a model or give a CI job permission to post…",
    "popular": 5
  },
  {
    "title": "What you need",
    "section": "Getting started",
    "url": "guide/getting-started.html#what-you-need",
    "group": "Start",
    "snippet": "Python 3.10 or newer for the source install and local CLI. A full git clone. Groundtruth diffs against the base ref ( base...head ), which…",
    "content": "Python 3.10 or newer for the source install and local CLI. A full git clone. Groundtruth diffs against the base ref ( base...head ), which a shallow clone does not contain. Every integration guide shows how to turn shallow clones off. No model key for the dry-run. For live reviews, use a provider key or a local Ollama model. Provider and local-model setup is in Configuration . ripgrep ( rg ) is optional. Without it, the Python fallback searches for callers using the same filters."
  },
  {
    "title": "Install the CLI",
    "section": "Getting started",
    "url": "guide/getting-started.html#install-the-cli",
    "group": "Start",
    "snippet": "These commands install the current source in a virtual environment on macOS or Linux.",
    "content": "These commands install the current source in a virtual environment on macOS or Linux. git clone https://github.com/groundtruth-code-review/groundtruth-code-review.git cd groundtruth-code-review python3 -m venv .venv source .venv/bin/activate python -m pip install -e ."
  },
  {
    "title": "Try it first without a key",
    "section": "Getting started",
    "url": "guide/getting-started.html#try-it-first-without-a-key",
    "group": "Start",
    "snippet": "Keep the virtual environment active. Replace /path/to/your/repo with a local checkout on a branch that has commits ahead of main . Change…",
    "content": "Keep the virtual environment active. Replace /path/to/your/repo with a local checkout on a branch that has commits ahead of main . Change --base if your target branch has a different name. Groundtruth may download a language grammar on first use. groundtruth review \\ --repo /path/to/your/repo \\ --base main \\ --head HEAD \\ --dry-run --format text For example, a small fixture diff produced this text output in a local run (model, token count, and estimate depend on the diff and configured model): dry run — no LLM review call made (estimate covers the review pass only) model anthropic/claude-sonnet-5 · estimated cost $0.0135 · 510 prompt tokens No findings survived the quality gate. The last line appears even in a dry run. No findings have been evaluated yet. The estimate covers the review pass only. To run a live review, configure your provider and repeat the command without --dry-run . Verification and summary calls may add to the cost."
  },
  {
    "title": "Add it to CI",
    "section": "Getting started",
    "url": "guide/getting-started.html#add-it-to-ci",
    "group": "Start",
    "snippet": "On GitHub Actions, a complete install is one workflow file and one repository secret: Add ANTHROPIC_API_KEY under Settings → Secrets and…",
    "content": "On GitHub Actions, a complete install is one workflow file and one repository secret: # .github/workflows/groundtruth.yml on: pull_request concurrency: group: groundtruth-${{ github.event.pull_request.number }} cancel-in-progress: true permissions: contents: read pull-requests: write jobs: review: runs-on: ubuntu-latest steps: - uses: actions/checkout@v7 with: { fetch-depth: 0 } - uses: groundtruth-code-review/groundtruth-code-review/adapters/github@main with: { model: anthropic/claude-sonnet-5 } env: ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }} Add ANTHROPIC_API_KEY under Settings → Secrets and variables → Actions . For live reviews, the model name and its matching key must agree. GitLab CI and Bitbucket Cloud examples, container status, and token requirements are in Integrations . Three settings to include. fetch-depth: 0 gives the job the history it needs to diff against the base ref. pull-requests: write lets the job's GITHUB_TOKEN post reviews and summary comments. concurrency cancels an older run when you push again so two jobs never race to overwrite the summary marker — see what happens if I push twice quickly ."
  },
  {
    "title": "What lands on a pull request",
    "section": "Getting started",
    "url": "guide/getting-started.html#what-lands-on-a-pull-request",
    "group": "Start",
    "snippet": "Every platform adapter reads the same JSON from groundtruth review --format json and posts two things: One summary comment , created on…",
    "content": "Every platform adapter reads the same JSON from groundtruth review --format json and posts two things: One summary comment , created on the first run and updated in place on later pushes. It groups findings by file, reports model and cost metadata, and carries hidden fingerprint and last-reviewed-SHA HTML markers. Inline comments for findings that pass verification. GitHub groups them in one pull request review. GitLab posts merge request discussions and Bitbucket Cloud posts individual comments. Each inline comment carries four parts when available: Severity, category, and confidence (for example, HIGH · correctness · confidence 0.81 ) plus the finding title. A concise explanation saying why the bug happens and what can go wrong. The exact quoted code and, when a drop-in replacement exists, a committable suggestion block you can apply directly from the GitHub UI. A proof badge when a finding was established mechanically rather than guessed by a model — either from Tree-sitter AST proofs or from an ingested --sarif static analyzer report. If nothing clears the quality gate, Groundtruth updates the summary comment to say so and posts zero inline comments. Silence on a clean diff is the intended outcome."
  },
  {
    "title": "Next",
    "section": "Getting started",
    "url": "guide/getting-started.html#next",
    "group": "Start",
    "snippet": "Configuration — choose a model, set its environment key, and tune review limits. Integrations — set up GitHub, GitLab, Bitbucket Cloud…",
    "content": "Configuration — choose a model, set its environment key, and tune review limits. Integrations — set up GitHub, GitLab, Bitbucket Cloud, and container CI. Proofs & SARIF — see what the AST parser proves without a model and how to attach ruff , mypy , tsc , semgrep , or golangci-lint . Security & trust model — how Groundtruth stays safe on fork pull requests and pull_request_target workflows."
  },
  {
    "title": "Configuration",
    "section": "Guide",
    "url": "guide/configuration.html",
    "group": "Start",
    "snippet": "Configuration lives in .groundtruth.yml (and optional .groundtruth-rules.md ) at the repository root, loaded from --base by default so a…",
    "popular": 4
  },
  {
    "title": "Interactive config builder",
    "section": "Configuration",
    "url": "guide/configuration.html#interactive-config-builder",
    "group": "Start",
    "snippet": "Choose a provider and model ID to generate .groundtruth.yml and a CLI command. Use a model available to your account. Save the file on the…",
    "content": "Choose a provider and model ID to generate .groundtruth.yml and a CLI command. Use a model available to your account. Save the file on the base branch before running the command. Enter any model ID available to your account. Provider anthropic openai ollama nvidia_nim groq openrouter gemini azure Custom endpoint Review model ID Verify model (optional) Min confidence 0.70 Max concurrency 4 Fail CI on severity never high medium low info Enable deterministic AST proofs Use default path exclusions Ingest SARIF report ( --sarif results.sarif ) Incremental review ( --since <sha> ) .groundtruth.yml model: anthropic/claude-sonnet-5 min_confidence: 0.7 max_concurrency: 4 proofs: true use_default_excludes: true CLI command groundtruth review --repo . --base origin/main --head HEAD --format text"
  },
  {
    "title": "The file is safe to commit",
    "section": "Configuration",
    "url": "guide/configuration.html#the-file-is-safe-to-commit",
    "group": "Start",
    "snippet": "Not as a convention — as an enforced rule. config.py refuses to load any YAML containing key-shaped values ( sk-... prefixes or opaque 32+…",
    "content": "Not as a convention — as an enforced rule. config.py refuses to load any YAML containing key-shaped values ( sk-... prefixes or opaque 32+ character tokens) and rejects endpoint keys ( llm_base_url , base_url , api_base , verify_base_url , summary_base_url ) by name. See Security & trust model for why both rules exist. API keys and custom endpoints come exclusively from environment variables or CLI flags set by whoever owns the runner."
  },
  {
    "title": "A complete file",
    "section": "Configuration",
    "url": "guide/configuration.html#a-complete-file",
    "group": "Start",
    "snippet": "# .groundtruth.yml model: anthropic/claude-sonnet-5 # or openai/gpt-4o, ollama/qwen2.5-coder, ... max_cost_per_run: 1.00 # whole-run…",
    "content": "# .groundtruth.yml model: anthropic/claude-sonnet-5 # or openai/gpt-4o, ollama/qwen2.5-coder, ... max_cost_per_run: 1.00 # whole-run ceiling, in USD min_confidence: 0.7 # combined confidence (reviewer x skeptic) to post max_inline_comments: 10 # cap on inline findings per review context_token_budget: 25000 # token ceiling for assembled context caller_depth: 2 # caller hops to follow (1 to 3) include_callees: true # include definitions of functions called on added lines max_diff_tokens_per_call: 6000 # larger files are split into hunk groups summary: true # stage-6 grouped summary comment proofs: true # deterministic AST signature-break & deleted-symbol proofs dimensions: [correctness, security, conventions] # Optional: path filtering, concurrency, and repository rules use_default_excludes: true # skip lockfiles, minified, generated, and vendored paths exclude_paths: [] # extra repo-relative glob patterns to skip max_concurrency: 4 # bounded parallel file reviews & skeptic calls (1-16) rules_file: .groundtruth-rules.md # markdown rules loaded from --base by default # Optional: cheaper or cross-provider model for checking and summary stages # verify_model: openai/gpt-4o-mini # summary_model: openai/gpt-4o-mini # Optional: allowlisted sampling parameters (temperature, top_p, max_tokens) # model_params: {temperature: 1, top_p: 1, max_tokens: 16384} # verify_model_params: {temperature: 0.1, max_tokens: 2048} # summary_model_params: {temperature: 0.1, max_tokens: 1024} # Endpoints are NEVER set here -- use GROUNDTRUTH_BASE_URL or --base-url."
  },
  {
    "title": "Every setting",
    "section": "Configuration",
    "url": "guide/configuration.html#every-setting",
    "group": "Start",
    "snippet": "Setting Default What it does model anthropic/claude-sonnet-5 provider/model string routed by Groundtruth’s native httpx client.…",
    "content": "Setting Default What it does model anthropic/claude-sonnet-5 provider/model string routed by Groundtruth’s native httpx client. verify_model same as model Model for the skeptic pass. Can use a different provider from model . summary_model same as verify_model Model for the stage-6 summary call. model_params temperature: 0.1, max_tokens: 4096 Sampling allowlist for model : temperature (0–2), top_p (0–1), max_tokens (1–65,536). verify_model_params follows its model Sampling settings for verify_model . Inherited from model_params only when the verifier runs the same model. summary_model_params follows its model Sampling settings for summary_model , inherited the same way. max_cost_per_run unset Whole-run ceiling in USD. Checked before review, before verification, and before summary. min_confidence 0.7 Minimum combined confidence ( reviewer × skeptic ) required to post. max_inline_comments 10 Cap on inline findings per run. Survivors are ranked by severity × confidence before truncation. context_token_budget 25000 Token ceiling for assembled context. Optional blocks degrade to a signature line before being dropped. caller_depth 2 How many hops callers are followed (1–3). Hops past 1 are optional and dropped first under budget pressure. include_callees true Include definitions of uniquely defined functions called on added lines. max_diff_tokens_per_call 6000 Files larger than this are split into hunk groups rather than truncated. No hunk is skipped. summary true Enable the stage-6 call that groups verified findings into a short summary paragraph. proofs true Emit deterministic AST proofs for Python, TypeScript/JavaScript, and Go signature breaks and deleted symbols. dimensions [correctness, security, conventions] Review focus areas passed to stage 4. use_default_excludes true Skip lockfiles, minified bundles ( *.min.js , *.min.css , *.map ), generated code ( *.pb.go , *_pb2.py , *.generated.* , *.g.dart ), snapshots ( *.snap ), and vendor/ , node_modules/ , dist/ , build/ . exclude_paths [] Extra repo-relative glob patterns excluded before diff context or review runs. max_concurrency 4 Bounded worker pool size (1–16) for parallel file reviews and skeptic cross-examinations. rules_file .groundtruth-rules.md Optional markdown file of repository conventions injected into the review prompt (loaded from --base by default)."
  },
  {
    "title": "Native provider routing",
    "section": "Configuration",
    "url": "guide/configuration.html#native-provider-routing",
    "group": "Start",
    "snippet": "Groundtruth talks directly to providers over httpx using two wire protocols — Anthropic Messages API (with cache_control prompt caching)…",
    "content": "Groundtruth talks directly to providers over httpx using two wire protocols — Anthropic Messages API (with cache_control prompt caching) and OpenAI-compatible Chat Completions (plus Azure deployment URLs). No gateway library sits in between: Prefix / Format Protocol & Default Endpoint API Key Env Var(s) anthropic/<model> (or claude-... ) Anthropic Messages · https://api.anthropic.com/v1/messages (prompt caching enabled) ANTHROPIC_API_KEY openai/<model> OpenAI Chat Completions · https://api.openai.com/v1/chat/completions OPENAI_API_KEY azure/<deployment> Azure OpenAI · AZURE_API_BASE ( AZURE_API_VERSION default 2024-10-21 ) AZURE_API_KEY nvidia_nim/<vendor/model> OpenAI-compatible · https://integrate.api.nvidia.com/v1 NVIDIA_NIM_API_KEY or NVIDIA_API_KEY groq/<model> OpenAI-compatible · https://api.groq.com/openai/v1 GROQ_API_KEY openrouter/<vendor/model> OpenAI-compatible · https://openrouter.ai/api/v1 OPENROUTER_API_KEY gemini/<model> (or google/<model> ) OpenAI-compatible · https://generativelanguage.googleapis.com/v1beta/openai GEMINI_API_KEY or GOOGLE_API_KEY ollama/<model> OpenAI-compatible · http://localhost:11434/v1 (or OLLAMA_API_BASE ) None required (optional OLLAMA_API_KEY ) Custom endpoint ( GROUNDTRUTH_BASE_URL ) Routes the stage’s wire protocol to your URL (OpenAI proxy, vLLM, LiteLLM proxy, etc.) Provider key or GROUNDTRUTH_API_KEY / OPENAI_API_KEY"
  },
  {
    "title": "Repository rules (.groundtruth-rules.md)",
    "section": "Configuration",
    "url": "guide/configuration.html#repository-rules-groundtruth-rules-md",
    "group": "Start",
    "snippet": "Keep repo-specific conventions in .groundtruth-rules.md (or set rules_file in .groundtruth.yml ). When present, its contents are appended…",
    "content": "Keep repo-specific conventions in .groundtruth-rules.md (or set rules_file in .groundtruth.yml ). When present, its contents are appended inside a <repository_rules> block in the stage-4 review prompt: <!-- .groundtruth-rules.md --> - All HTTP handlers in `api/` must call `require_auth(request)` before touching the DB. - Never use `yaml.load()` without `SafeLoader`. - Ignore missing docstrings on test helpers under `tests/`. Like .groundtruth.yml , rules_file is read from --base by default so a pull request cannot inject instructions to ignore security checks. Pass --config-from-head when testing edits locally before merging."
  },
  {
    "title": "Making it quieter or louder",
    "section": "Configuration",
    "url": "guide/configuration.html#making-it-quieter-or-louder",
    "group": "Start",
    "snippet": "If the reviewer is posting too much: Raise min_confidence to 0.8 or 0.85 . Confidence is reviewer × skeptic , so raising this threshold…",
    "content": "If the reviewer is posting too much: Raise min_confidence to 0.8 or 0.85 . Confidence is reviewer × skeptic , so raising this threshold cuts anything either model hedged on. Lower max_inline_comments to 3 or 5 . Findings are ranked by severity × confidence first. Narrow dimensions to [correctness, security] to suppress subjective style and convention notes. If it is too quiet, run with --format text and inspect the gate drop summary: No findings survived the quality gate — 4 dropped (3 low confidence, 1 hallucination). When a finding drops for low confidence, inspect its score before adjusting min_confidence . If there are no candidates, check review_incomplete and review_failures in the JSON output. A dry run with --format json lists excluded files in skipped_files and context removed to stay within budget in context_cut ."
  },
  {
    "title": "Review with a different model",
    "section": "Configuration",
    "url": "guide/configuration.html#review-with-a-different-model",
    "group": "Start",
    "snippet": "Code written by one frontier model can be reviewed by another. The review model is your choice and doesn’t depend on what wrote the code.…",
    "content": "Code written by one frontier model can be reviewed by another. The review model is your choice and doesn’t depend on what wrote the code. If your team writes with Gemini Helium, for example, Claude Opus 5.6 can review every pull request: # Your coding assistant: Gemini Helium (or any other) # Your reviewer: model: anthropic/claude-opus-5-6 model_params: {max_tokens: 16384} # room for the model to reason Set ANTHROPIC_API_KEY in your CI environment and open a pull request. Swap the pair whenever you like: the same line accepts OpenAI, Gemini, Groq, OpenRouter, Azure, NVIDIA NIM or a local Ollama model. Watch the demo to see a review from start to finish."
  },
  {
    "title": "Verify with a different provider",
    "section": "Configuration",
    "url": "guide/configuration.html#verify-with-a-different-provider",
    "group": "Start",
    "snippet": "Three stages call a model, and each can point to a different model and provider: Why independence helps: two runs of the same model share…",
    "content": "Three stages call a model, and each can point to a different model and provider: # Claude proposes, GPT cross-examines and summarizes model: anthropic/claude-sonnet-5 verify_model: openai/gpt-4o-mini summary_model: openai/gpt-4o-mini Why independence helps: two runs of the same model share the same training and blind spots. Cross-examining with a different provider gives the skeptic pass genuine independence — and the verifier is never told which model proposed the finding. Provide keys for every active provider. A Claude-plus-GPT configuration needs both ANTHROPIC_API_KEY and OPENAI_API_KEY set in the environment. Measure the difference on your cases with groundtruth eval --live : # Same provider for both stages groundtruth eval --live --model anthropic/claude-sonnet-5 \\ --verify-model anthropic/claude-haiku-4-5-20251001 # Cross-provider skeptic groundtruth eval --live --model anthropic/claude-sonnet-5 \\ --verify-model openai/gpt-4o-mini"
  },
  {
    "title": "Sampling settings & endpoints",
    "section": "Configuration",
    "url": "guide/configuration.html#sampling-settings-endpoints",
    "group": "Start",
    "snippet": "Reasoning models often expect temperature: 1 and spend part of max_tokens thinking before emitting JSON. Configure them per stage without…",
    "content": "Reasoning models often expect temperature: 1 and spend part of max_tokens thinking before emitting JSON. Configure them per stage without leaking those settings to a different verifier model: model: nvidia_nim/moonshotai/kimi-k3 model_params: {temperature: 1, top_p: 1, max_tokens: 16384} verify_model: nvidia_nim/z-ai/glm-5.3-flash verify_model_params: {temperature: 0.1, max_tokens: 2048} stream is always rejected (JSON verification requires the complete response), and only temperature , top_p , and max_tokens are accepted. To override endpoints per stage, use environment variables or CLI flags (flags win over env): Stage Environment variable Flag review (and default) GROUNDTRUTH_BASE_URL --base-url verify GROUNDTRUTH_VERIFY_BASE_URL --verify-base-url summary GROUNDTRUTH_SUMMARY_BASE_URL --summary-base-url When using NVIDIA’s API catalog ( https://integrate.api.nvidia.com/v1 ), always keep the nvidia_nim/ prefix ahead of the vendor model id (e.g. nvidia_nim/openai/gpt-oss-20b ) and supply NVIDIA_NIM_API_KEY (or NVIDIA_API_KEY )."
  },
  {
    "title": "CLI flags",
    "section": "Configuration",
    "url": "guide/configuration.html#cli-flags",
    "group": "Start",
    "snippet": "Flag Effect --repo Path to the git repository (default: current directory). --base / --head Base ref (required) and head ref (default…",
    "content": "Flag Effect --repo Path to the git repository (default: current directory). --base / --head Base ref (required) and head ref (default: HEAD ). --since Incremental review: diff since this SHA if it is an ancestor of --head , falling back to --base...--head after a rebase or force-push. --sarif Ingest a SARIF 2.1.0 report from an external analyzer (repeatable). Findings inside changed hunks enter as proven findings. --fail-on Exit with code 2 after printing the review if any verified finding meets or exceeds high , medium , low , or info . --fail-on-incomplete Exit with code 2 when all review LLM calls failed ( review_incomplete: true ). --config Explicit path to a YAML config file instead of reading from git. --config-from-head Read .groundtruth.yml and rules_file from working tree / --head instead of --base (for local development). --model Override model for this run. --dry-run Assemble context, estimate tokens/cost, and exit without calling an LLM. --no-summary Skip stage-6 summary generation even when enabled in config. --no-proofs Disable deterministic AST proofs (useful in eval --live to measure the model alone). --seen-fingerprint Fingerprint already posted on this PR (repeatable); adapters pass these automatically. --format json (for adapters and ingest) or text (for humans). --diff Read a unified diff from a file or - (stdin) instead of running git diff . --base-url / --verify-base-url / --summary-base-url Per-stage endpoint overrides."
  },
  {
    "title": "model",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-model",
    "snippet": "anthropic/claude-sonnet-5 provider/model string routed by Groundtruth’s native httpx client."
  },
  {
    "title": "verify_model",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-verify_model",
    "snippet": "same as model Model for the skeptic pass. Can use a different provider from model ."
  },
  {
    "title": "summary_model",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-summary_model",
    "snippet": "same as verify_model Model for the stage-6 summary call."
  },
  {
    "title": "model_params",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-model_params",
    "snippet": "temperature: 0.1, max_tokens: 4096 Sampling allowlist for model : temperature (0–2), top_p (0–1), max_tokens (1–65,536)."
  },
  {
    "title": "verify_model_params",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-verify_model_params",
    "snippet": "follows its model Sampling settings for verify_model . Inherited from model_params only when the verifier runs the same model."
  },
  {
    "title": "summary_model_params",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-summary_model_params",
    "snippet": "follows its model Sampling settings for summary_model , inherited the same way."
  },
  {
    "title": "max_cost_per_run",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-max_cost_per_run",
    "snippet": "unset Whole-run ceiling in USD. Checked before review, before verification, and before summary."
  },
  {
    "title": "min_confidence",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-min_confidence",
    "snippet": "0.7 Minimum combined confidence ( reviewer × skeptic ) required to post."
  },
  {
    "title": "max_inline_comments",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-max_inline_comments",
    "snippet": "10 Cap on inline findings per run. Survivors are ranked by severity × confidence before truncation."
  },
  {
    "title": "context_token_budget",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-context_token_budget",
    "snippet": "25000 Token ceiling for assembled context. Optional blocks degrade to a signature line before being dropped."
  },
  {
    "title": "caller_depth",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-caller_depth",
    "snippet": "2 How many hops callers are followed (1–3). Hops past 1 are optional and dropped first under budget pressure."
  },
  {
    "title": "include_callees",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-include_callees",
    "snippet": "true Include definitions of uniquely defined functions called on added lines."
  },
  {
    "title": "max_diff_tokens_per_call",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-max_diff_tokens_per_call",
    "snippet": "6000 Files larger than this are split into hunk groups rather than truncated. No hunk is skipped."
  },
  {
    "title": "summary",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-summary",
    "snippet": "true Enable the stage-6 call that groups verified findings into a short summary paragraph."
  },
  {
    "title": "proofs",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-proofs",
    "snippet": "true Emit deterministic AST proofs for Python, TypeScript/JavaScript, and Go signature breaks and deleted symbols."
  },
  {
    "title": "dimensions",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-dimensions",
    "snippet": "[correctness, security, conventions] Review focus areas passed to stage 4."
  },
  {
    "title": "use_default_excludes",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-use_default_excludes",
    "snippet": "true Skip lockfiles, minified bundles ( *.min.js , *.min.css , *.map ), generated code ( *.pb.go , *_pb2.py , *.generated.* , *.g.dart )…"
  },
  {
    "title": "exclude_paths",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-exclude_paths",
    "snippet": "[] Extra repo-relative glob patterns excluded before diff context or review runs."
  },
  {
    "title": "max_concurrency",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-max_concurrency",
    "snippet": "4 Bounded worker pool size (1–16) for parallel file reviews and skeptic cross-examinations."
  },
  {
    "title": "rules_file",
    "section": "Configuration",
    "group": "Reference",
    "url": "guide/configuration.html#setting-rules_file",
    "snippet": ".groundtruth-rules.md Optional markdown file of repository conventions injected into the review prompt (loaded from --base by default)."
  },
  {
    "title": "--repo",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-repo",
    "snippet": "Path to the git repository (default: current directory)."
  },
  {
    "title": "--base",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-base",
    "snippet": "Base ref (required) and head ref (default: HEAD )."
  },
  {
    "title": "--head",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-base",
    "snippet": "Base ref (required) and head ref (default: HEAD )."
  },
  {
    "title": "--since",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-since",
    "snippet": "Incremental review: diff since this SHA if it is an ancestor of --head , falling back to --base...--head after a rebase or force-push."
  },
  {
    "title": "--sarif",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-sarif",
    "snippet": "Ingest a SARIF 2.1.0 report from an external analyzer (repeatable). Findings inside changed hunks enter as proven findings."
  },
  {
    "title": "--fail-on",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-fail-on",
    "snippet": "Exit with code 2 after printing the review if any verified finding meets or exceeds high , medium , low , or info ."
  },
  {
    "title": "--fail-on-incomplete",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-fail-on-incomplete",
    "snippet": "Exit with code 2 when all review LLM calls failed ( review_incomplete: true )."
  },
  {
    "title": "--config",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-config",
    "snippet": "Explicit path to a YAML config file instead of reading from git."
  },
  {
    "title": "--config-from-head",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-config-from-head",
    "snippet": "Read .groundtruth.yml and rules_file from working tree / --head instead of --base (for local development)."
  },
  {
    "title": "--model",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-model",
    "snippet": "Override model for this run."
  },
  {
    "title": "--dry-run",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-dry-run",
    "snippet": "Assemble context, estimate tokens/cost, and exit without calling an LLM."
  },
  {
    "title": "--no-summary",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-no-summary",
    "snippet": "Skip stage-6 summary generation even when enabled in config."
  },
  {
    "title": "--no-proofs",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-no-proofs",
    "snippet": "Disable deterministic AST proofs (useful in eval --live to measure the model alone)."
  },
  {
    "title": "--seen-fingerprint",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-seen-fingerprint",
    "snippet": "Fingerprint already posted on this PR (repeatable); adapters pass these automatically."
  },
  {
    "title": "--format",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-format",
    "snippet": "json (for adapters and ingest) or text (for humans)."
  },
  {
    "title": "--diff",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-diff",
    "snippet": "Read a unified diff from a file or - (stdin) instead of running git diff ."
  },
  {
    "title": "--base-url",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-base-url",
    "snippet": "Per-stage endpoint overrides."
  },
  {
    "title": "--verify-base-url",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-base-url",
    "snippet": "Per-stage endpoint overrides."
  },
  {
    "title": "--summary-base-url",
    "section": "CLI flags",
    "group": "Reference",
    "url": "guide/configuration.html#flag-base-url",
    "snippet": "Per-stage endpoint overrides."
  },
  {
    "title": "Proofs & SARIF",
    "section": "Guide",
    "url": "guide/proofs-and-sarif.html",
    "group": "Architecture",
    "snippet": "Most findings start as an LLM hypothesis that a skeptic model has to cross-examine. Two sources skip that guesswork because the answer is…",
    "popular": 2
  },
  {
    "title": "Why deterministic proofs beat LLM guessing",
    "section": "Proofs & SARIF",
    "url": "guide/proofs-and-sarif.html#why-deterministic-proofs-beat-llm-guessing",
    "group": "Architecture",
    "snippet": "Asking a language model “did any caller break because of this parameter change?” fails in two predictable ways: either a relevant caller…",
    "content": "Asking a language model “did any caller break because of this parameter change?” fails in two predictable ways: either a relevant caller fell outside a tight token budget, or one of the two models hedges and drops a real break below min_confidence . When a claim can be checked directly against syntax trees or an external analyzer’s SARIF output, Groundtruth attaches a proof string and places the finding ahead of LLM proposals in the pipeline: Skips the skeptic LLM call. There is no opinion to second-guess — and if the LLM also proposes the same break, fingerprint dedupe keeps the proven finding and drops the duplicate. Still passes all free gate checks. Proven and SARIF findings still go through quote grounding, diff-hunk location verification, and fingerprint deduplication before posting. Runs with zero code execution. Everything happens by parsing source files in memory or reading a SARIF JSON report produced earlier in your CI job."
  },
  {
    "title": "AST signature-break proofs",
    "section": "Proofs & SARIF",
    "url": "guide/proofs-and-sarif.html#ast-signature-break-proofs",
    "group": "Architecture",
    "snippet": "prove_signature_breaks in src/groundtruth_review/proof.py compares the base and head ASTs of every function whose signature changed in…",
    "content": "prove_signature_breaks in src/groundtruth_review/proof.py compares the base and head ASTs of every function whose signature changed in Python , TypeScript / TSX / JavaScript / JSX , and Go . For each changed function, it inspects up to 20 callers across the repository and tests whether each call site binds to the new parameter list: Missing required positional or keyword/named arguments. Too many positional arguments passed to a tightened signature. Unknown keyword arguments whose parameter name was renamed or removed. A call is only reported if it fails to bind to the head signature and could have bound to the base signature . Pre-existing bugs that were already broken before the PR are ignored. Proven findings report confidence 0.95 , anchor on the changed signature line in the diff, and cite up to three broken call sites in the title and proof string."
  },
  {
    "title": "Deleted-symbol proofs",
    "section": "Proofs & SARIF",
    "url": "guide/proofs-and-sarif.html#deleted-symbol-proofs",
    "group": "Architecture",
    "snippet": "prove_deleted_symbols catches a break that sits outside the diff: deleting a top-level function (or deleting an entire file) while callers…",
    "content": "prove_deleted_symbols catches a break that sits outside the diff: deleting a top-level function (or deleting an entire file) while callers elsewhere in the repository still invoke it. When a top-level function disappears in Python, TypeScript/JavaScript, or Go, Groundtruth searches the repository for remaining call sites, verifies that the symbol is no longer defined anywhere in the codebase, anchors the finding on the deleted header line (grounded against base source), and attaches the live call sites as proof."
  },
  {
    "title": "Precision rules",
    "section": "Proofs & SARIF",
    "url": "guide/proofs-and-sarif.html#precision-rules",
    "group": "Architecture",
    "snippet": "A proof is posted only when the call and the changed symbol match unambiguously. proof.py applies these rules, and everything else goes to…",
    "content": "A proof is posted only when the call and the changed symbol match unambiguously. proof.py applies these rules, and everything else goes to the model and skeptic: Unique definition required. The symbol name must be defined 1 time in the repository for signature changes, or 0 times for deleted symbols. If two unrelated modules define process() , proofs stand down and the LLM/skeptic path handles it. Import / module binding across files. Cross-file callers must visibly import the symbol from the changed file’s module (or, in Go, import the changed file’s package using go.mod module resolution). A bare loads(x) imported from stdlib json will never be confused with a local loads() . Python methods scoped to self . Instance methods are only proved against self.method(...) calls in the same file, because obj.method(...) cannot be bound reliably without whole-program type inference. Dynamic call shapes skipped. Calls passing *args , **kwargs , JS/TS ...spread , or Go variadic xs... are skipped because their arity is unknown statically. Decorated functions skipped. Decorators can wrap or alter effective parameters at runtime, so decorated definitions are left to the model. You can turn AST proofs off via proofs: false in .groundtruth.yml or --no-proofs on the CLI (including groundtruth eval --live --no-proofs when benchmarking model recall alone)."
  },
  {
    "title": "SARIF 2.1.0 ingestion (--sarif)",
    "section": "Proofs & SARIF",
    "url": "guide/proofs-and-sarif.html#sarif-2-1-0-ingestion-sarif",
    "group": "Architecture",
    "snippet": "Pass one or more SARIF 2.1.0 files with --sarif <path> (repeatable) to merge deterministic static-analyzer findings into the exact same PR…",
    "content": "Pass one or more SARIF 2.1.0 files with --sarif <path> (repeatable) to merge deterministic static-analyzer findings into the exact same PR review: groundtruth review \\ --repo . \\ --base origin/main \\ --head HEAD \\ --sarif ruff.sarif \\ --sarif semgrep.sarif \\ --format json src/groundtruth_review/sarif.py processes each SARIF run with strict diff scoping: Changed-hunk filter: artifact URIs are normalized to repo-relative POSIX paths, and results outside the PR’s changed hunks are dropped — so turning on a linter never floods a PR with pre-existing legacy warnings. Suppression & status respect: results with kind: \"pass\" / \"notApplicable\" or non-empty suppressions are skipped. Quote grounding: the source line at startLine is read from head source (minimum 8 characters) so every SARIF finding passes the same grounding check. Severity & category mapping: SARIF levels map to Groundtruth severities ( error → high , warning → medium , note → low , none → info ), and rules with security-severity , security tags, or CWE patterns map to security (otherwise correctness ). Proof badge & confidence: findings carry proof: \"Reported by static analyzer: <tool> (<rule_id>)\" and confidence 0.95 ."
  },
  {
    "title": "CI recipes for popular analyzers",
    "section": "Proofs & SARIF",
    "url": "guide/proofs-and-sarif.html#ci-recipes-for-popular-analyzers",
    "group": "Architecture",
    "snippet": "Generate SARIF in a preceding CI step, then hand the file(s) to groundtruth review : Combine multiple reports in one review run:",
    "content": "Generate SARIF in a preceding CI step, then hand the file(s) to groundtruth review : # Python: Ruff ruff check --output-format sarif -o ruff.sarif . # Python: Mypy (via mypy-to-sarif / sarif-om converter or CI wrapper) mypy src/ --no-error-summary | mypy-sarif > mypy.sarif # TypeScript: tsc (via microsoft/sarif-sdk or @microsoft/ts-sarif) npx tsc --noEmit --pretty false | npx sarif-tsc -o tsc.sarif # Multi-language security: Semgrep semgrep scan --config auto --sarif --output semgrep.sarif # Go: golangci-lint (v1 --out-format sarif; v2 --output.sarif.path) golangci-lint run --out-format sarif > golangci.sarif Combine multiple reports in one review run: groundtruth review \\ --repo . \\ --base origin/main \\ --head HEAD \\ --sarif ruff.sarif \\ --sarif semgrep.sarif \\ --fail-on high"
  },
  {
    "title": "What gets sent",
    "section": "Guide",
    "url": "guide/what-gets-sent.html",
    "group": "Architecture",
    "snippet": "This is the question a security review asks first, so here it is precisely, per call, straight from the modules that build the prompts.",
    "popular": 0
  },
  {
    "title": "Three calls, and what each carries",
    "section": "What gets sent",
    "url": "guide/what-gets-sent.html#three-calls-and-what-each-carries",
    "group": "Architecture",
    "snippet": "Call What is in the prompt How many Stage 4 — propose One changed file’s diff (or hunk group if over max_diff_tokens_per_call ), plus its…",
    "content": "Call What is in the prompt How many Stage 4 — propose One changed file’s diff (or hunk group if over max_diff_tokens_per_call ), plus its per-file scoped context from blocks_for_file : enclosing functions, callers of changed functions, callees on added lines, and deleted-symbol blocks. One per changed file (or hunk group), bounded by max_concurrency Stage 5 — verify One candidate finding’s title, category, optional explanation, and quoted line, plus per-finding scoped evidence : that file’s rendered diff and blocks_for_file context blocks. One per unproved AI candidate that passed free checks Stage 6 — summarize Verified findings only: severity, file, line, category, title, quoted line, and explanation. No full diff, no context blocks. One per pull request Stages 1, 2, 3, and 7 make zero model calls. Git diffing, Tree-sitter parsing, caller/callee search, deterministic AST proofs, SARIF parsing, quote grounding, fingerprinting, and ranking all happen locally."
  },
  {
    "title": "Per-file scoping and pure deletions",
    "section": "What gets sent",
    "url": "guide/what-gets-sent.html#per-file-scoping-and-pure-deletions",
    "group": "Architecture",
    "snippet": "Large pull requests often touch dozens of files across unrelated modules. Instead of sending every file’s callers to every review call…",
    "content": "Large pull requests often touch dozens of files across unrelated modules. Instead of sending every file’s callers to every review call, blocks_for_file(ctx.blocks, path) tags each context block with its source_files so each file’s review prompt — and each finding’s stage-5 skeptic prompt — sees only the context relevant to that file. For pure-deletion diffs (removing lines inside a function, removing a type definition, or deleting an entire file), diffmap.py tracks deleted_lines and is_deleted , and engine.py pulls the deleted function or type chunks from base_sources (labeled #L..-.. (deleted) ). Callers of deleted functions are promoted to must-include, and deleted-line findings ground against base source rather than failing because the lines are gone from HEAD ."
  },
  {
    "title": "Anthropic prompt caching & local cost tracking",
    "section": "What gets sent",
    "url": "guide/what-gets-sent.html#anthropic-prompt-caching-local-cost-tracking",
    "group": "Architecture",
    "snippet": "When calling Anthropic’s Messages API ( anthropic/... or claude-... ), llm/providers.py automatically attaches cache_control: {\"type\"…",
    "content": "When calling Anthropic’s Messages API ( anthropic/... or claude-... ), llm/providers.py automatically attaches cache_control: {\"type\": \"ephemeral\"} to the system prompt (which carries .groundtruth-rules.md ) and any shared cache_context block. Across multi-file PRs and parallel skeptic checks, repeated prefixes hit Anthropic’s prompt cache instead of paying full input rate on every call. Pricing and estimates stay 100% local. Token estimates (~3.5 chars/token) and cost calculations use Groundtruth’s bundled pricing registry ( src/groundtruth_review/llm/pricing.py ) — zero external gateway calls. Every run reports both pre-flight estimated_cost_usd and provider-reported usage ( actual_prompt_tokens , actual_completion_tokens , actual_cached_tokens , and actual_cost_usd ) in its JSON output."
  },
  {
    "title": "What never leaves",
    "section": "What gets sent",
    "url": "guide/what-gets-sent.html#what-never-leaves",
    "group": "Architecture",
    "snippet": "Files outside the diff and assembled context. Unrelated files in the repository are never read into a prompt. Setting caller_depth: 1 and…",
    "content": "Files outside the diff and assembled context. Unrelated files in the repository are never read into a prompt. Setting caller_depth: 1 and include_callees: false narrows context further to direct callers only, and --dry-run previews the exact context before any network call. Secrets Groundtruth recognizes in your code. Every model call goes through LlmClient.complete_json , which first replaces known key formats, private keys, passwords in URLs, and values assigned to names like password or api_key with [redacted] . A secret hard-coded on a changed line is still reported, without its value. A copy of your code for indexing. Context is found by parsing and text search on the runner’s own checkout. There are no embeddings, no vector database and no remote index. Your API key, anywhere except the provider header. Keys are read only from environment variables, scrubbed from error logs by redact.py , and banned from .groundtruth.yml . To an endpoint chosen by the pull request. Endpoints cannot live in .groundtruth.yml ; only environment variables and CLI flags set by the runner owner decide where requests go. Telemetry. Groundtruth has no telemetry, no analytics ping, and no project-operated backend."
  },
  {
    "title": "Where requests go",
    "section": "What gets sent",
    "url": "guide/what-gets-sent.html#where-requests-go",
    "group": "Architecture",
    "snippet": "Directly to your configured provider via Groundtruth’s native httpx client (Anthropic Messages, OpenAI Chat Completions, Azure OpenAI…",
    "content": "Directly to your configured provider via Groundtruth’s native httpx client (Anthropic Messages, OpenAI Chat Completions, Azure OpenAI, NVIDIA NIM, Groq, OpenRouter, or Gemini). To an internal proxy or self-hosted endpoint via GROUNDTRUTH_BASE_URL / --base-url (authenticated with GROUNDTRUTH_API_KEY , OPENAI_API_KEY , or the stage’s provider key), letting org gateways enforce spend limits and central audit logs. Nowhere at all with model: ollama/<model> , where every call stays on http://localhost:11434/v1 (or OLLAMA_API_BASE ) and no code leaves your runner."
  },
  {
    "title": "The optional ingest server",
    "section": "What gets sent",
    "url": "guide/what-gets-sent.html#the-optional-ingest-server",
    "group": "Architecture",
    "snippet": "Only if you explicitly set GROUNDTRUTH_INGEST_URL (and GROUNDTRUTH_INGEST_TOKEN ). When configured, the CI adapter POSTs the run’s JSON…",
    "content": "Only if you explicitly set GROUNDTRUTH_INGEST_URL (and GROUNDTRUTH_INGEST_TOKEN ). When configured, the CI adapter POSTs the run’s JSON outcome — findings, dropped candidates, model/cost stats, and any collected thumbs-up/down or resolved-thread signals on GitHub/GitLab — to your own self-hosted server mode instance. Leave it unset and nothing is emitted beyond PR comments."
  },
  {
    "title": "Retention",
    "section": "What gets sent",
    "url": "guide/what-gets-sent.html#retention",
    "group": "Architecture",
    "snippet": "The CLI process is stateless: it starts, reads a diff, prints JSON/text, and exits. The only state carried between pushes without server…",
    "content": "The CLI process is stateless: it starts, reads a diff, prints JSON/text, and exits. The only state carried between pushes without server mode is a list of SHA-1 finding fingerprints and the last-reviewed SHA inside hidden HTML comments in the PR’s summary comment."
  },
  {
    "title": "Language support",
    "section": "Guide",
    "url": "guide/languages.html",
    "group": "Architecture",
    "snippet": "Three layers decide how deeply Groundtruth understands a file: Tree-sitter AST chunking, caller search across 18 file extensions, and…",
    "popular": 0
  },
  {
    "title": "Three capability layers",
    "section": "Language support",
    "url": "guide/languages.html#three-capability-layers",
    "group": "Architecture",
    "snippet": "Layer Coverage What it gives you AST chunking & type extraction Tree-sitter grammars (15 pre-baked in Docker image) Expands changed lines…",
    "content": "Layer Coverage What it gives you AST chunking & type extraction Tree-sitter grammars (15 pre-baked in Docker image) Expands changed lines to enclosing functions/classes/types and tracks signature changes. Cross-file caller & callee search 18 file extensions (listed below) Finds callers of changed/deleted symbols across the repo and definitions of newly called functions. Deterministic AST proofs Python, TypeScript/TSX, JavaScript/JSX, Go Mechanically proves broken caller bindings and deleted-symbol call sites without asking a second LLM."
  },
  {
    "title": "Language support matrix",
    "section": "Language support",
    "url": "guide/languages.html#language-support-matrix",
    "group": "Architecture",
    "snippet": "Language / Extensions AST Chunking Caller Search Callee / Type Extraction AST Proofs Python ( .py ) Yes Yes Yes ( def , class , self. /…",
    "content": "Language / Extensions AST Chunking Caller Search Callee / Type Extraction AST Proofs Python ( .py ) Yes Yes Yes ( def , class , self. / cls. ) Signature breaks + deleted symbols TypeScript / TSX ( .ts , .tsx ) Yes Yes Yes ( function , arrow/const, class , interface , type , this. ) Signature breaks + deleted symbols JavaScript / JSX ( .js , .jsx ) Yes Yes Yes ( function , arrow/const, class , this. ) Signature breaks + deleted symbols Go ( .go ) Yes Yes Yes ( func , receiver methods, type struct/interface ) Signature breaks + deleted symbols Rust ( .rs ) Yes Yes Yes ( fn , struct , trait , enum ) LLM + --sarif Java, C#, Kotlin, Swift, Scala ( .java , .cs , .kt , .swift , .scala ) Yes Yes Type chunks ( class / interface / struct ); method callees partial LLM + --sarif C, C++, Ruby, PHP ( .c , .h , .cpp , .hpp , .rb , .php ) Yes Yes def (Ruby), type chunks LLM + --sarif Other Tree-sitter languages (e.g. Bash, SQL, HCL) If grammar available No Enclosing block only LLM + --sarif See Proofs & SARIF for how signature-break and deleted-symbol proofs work, and how --sarif brings deterministic checks to any language."
  },
  {
    "title": "All 18 caller-search extensions",
    "section": "Language support",
    "url": "guide/languages.html#all-18-caller-search-extensions",
    "group": "Architecture",
    "snippet": "For every other file type , Groundtruth reviews the diff and adds the enclosing block when a grammar is available. Cross-file caller…",
    "content": ".py .js .jsx .ts .tsx .go .java .rb .rs .c .h .cpp .hpp .cs .php .kt .swift .scala For every other file type , Groundtruth reviews the diff and adds the enclosing block when a grammar is available. Cross-file caller search covers the 18 extensions above."
  },
  {
    "title": "AST callee and type extraction",
    "section": "Language support",
    "url": "guide/languages.html#ast-callee-and-type-extraction",
    "group": "Architecture",
    "snippet": "Two deterministic context rules go beyond simple line matching: Callee lookup on added lines: when added lines call name(...) or…",
    "content": "Two deterministic context rules go beyond simple line matching: Callee lookup on added lines: when added lines call name(...) or self.name(...) / cls.name(...) / this.name(...) , engine.py searches for uniquely defined functions matching def , function , func , fn , TS/JS const/let/var function/arrow assignments, Go receiver methods, or class/struct/interface/type definitions, and attaches their definitions as context. Type chunks on deleted or non-function edits: parse_type_chunks extracts class , struct , interface , and type blocks when edits or deletions fall outside a function body (such as changing a struct field or deleting an interface)."
  },
  {
    "title": "Air-gapped CI & pre-baked Docker grammars",
    "section": "Language support",
    "url": "guide/languages.html#air-gapped-ci-pre-baked-docker-grammars",
    "group": "Architecture",
    "snippet": "tree_sitter_language_pack downloads language grammars on demand when running locally. For air-gapped or restricted CI, the Dockerfile…",
    "content": "tree_sitter_language_pack downloads language grammars on demand when running locally. For air-gapped or restricted CI, the Dockerfile pre-bakes 15 Tree-sitter grammars directly into the non-root reviewer user’s cache during build: python javascript typescript tsx go java rust ruby c cpp csharp php kotlin swift scala Those 15 grammars cover all 18 caller-search extensions ( .h / .hpp map to C/C++, .jsx maps to JavaScript), so containerized runs work completely offline against internal model endpoints or Ollama."
  },
  {
    "title": "Built-in fallbacks and skipped directories",
    "section": "Language support",
    "url": "guide/languages.html#built-in-fallbacks-and-skipped-directories",
    "group": "Architecture",
    "snippet": "Missing or unparseable grammar: that file is reviewed from its raw diff lines, and the rest of the review continues normally. ripgrep…",
    "content": "Missing or unparseable grammar: that file is reviewed from its raw diff lines, and the rest of the review continues normally. ripgrep absent: pure-Python directory walk uses the exact same constants ( _SKIP_DIRS , _SEARCHABLE_EXT , 2 MB max file size) and returns identical hits. Skipped directories: caller search always ignores .git , node_modules , vendor , .venv , venv , __pycache__ , dist , build , .mypy_cache , and .pytest_cache , and skips files over 2 MB."
  },
  {
    "title": "Adding a language",
    "section": "Language support",
    "url": "guide/languages.html#adding-a-language",
    "group": "Architecture",
    "snippet": "_SEARCHABLE_EXT in src/groundtruth_review/context_engine/callers.py is a single set shared by both the rg and pure-Python search paths.…",
    "content": "_SEARCHABLE_EXT in src/groundtruth_review/context_engine/callers.py is a single set shared by both the rg and pure-Python search paths. Adding an extension there is a one-line change; adding deterministic proof rules in src/groundtruth_review/proof.py and test fixtures in cases/ is equally self-contained."
  },
  {
    "title": "Integrations",
    "section": "Guide",
    "url": "guide/integrations.html",
    "group": "Production",
    "snippet": "Every integration runs the same command and reads the same JSON. What differs between platforms is how the diff arrives and where comments…",
    "popular": 3
  },
  {
    "title": "GitHub Actions (and GitHub Enterprise Server)",
    "section": "Integrations",
    "url": "guide/integrations.html#github-actions-and-github-enterprise-server",
    "group": "Production",
    "snippet": "fetch-depth: 0 is required so git has the base commit to diff against. pull-requests: write lets the job’s GITHUB_TOKEN post reviews and…",
    "content": "# .github/workflows/groundtruth.yml on: pull_request concurrency: group: groundtruth-${{ github.event.pull_request.number }} cancel-in-progress: true permissions: contents: read pull-requests: write jobs: review: runs-on: ubuntu-latest steps: - uses: actions/checkout@v7 with: { fetch-depth: 0 } - uses: groundtruth-code-review/groundtruth-code-review/adapters/github@main with: model: anthropic/claude-sonnet-5 # Optional inputs: # fail-on: high # incremental: \"true\" # auto-resolve: \"true\" env: ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }} fetch-depth: 0 is required so git has the base commit to diff against. pull-requests: write lets the job’s GITHUB_TOKEN post reviews and update the summary comment. Batched PR review + committable suggestions: all inline comments submit in one POST /pulls/{pr}/reviews call (one notification), rendering GitHub ```suggestion blocks whenever suggested_fix is present. GitHub Enterprise Server: GITHUB_API_URL is read automatically by adapters/github/publish.py (including GraphQL resolution for /api/v3 endpoints). Action inputs ( adapters/github/action.yml ): fail-on : exit non-zero after posting if any finding meets or exceeds high , medium , low , or info . incremental : pass \"true\" to review only commits pushed since the last reviewed SHA marker via --since (automatically falls back to full PR diff after rebases). auto-resolve : defaults to \"true\" ; resolves earlier Groundtruth review threads via GraphQL once their finding disappears on re-reviewed files. To use a custom endpoint or cross-provider verifier, add the endpoint and both keys under env: : env: ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }} OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }} # Or for NVIDIA NIM: # NVIDIA_NIM_API_KEY: ${{ secrets.NVIDIA_NIM_API_KEY }} # GROUNDTRUTH_BASE_URL: https://integrate.api.nvidia.com/v1"
  },
  {
    "title": "Combining Groundtruth with SARIF in CI",
    "section": "Integrations",
    "url": "guide/integrations.html#combining-groundtruth-with-sarif-in-ci",
    "group": "Production",
    "snippet": "Run your fast linters first with SARIF output, then pass their reports to groundtruth review --sarif (or invoke the CLI directly after…",
    "content": "Run your fast linters first with SARIF output, then pass their reports to groundtruth review --sarif (or invoke the CLI directly after generating SARIF artifacts): # .github/workflows/groundtruth-sarif.yml on: pull_request permissions: contents: read pull-requests: write jobs: review: runs-on: ubuntu-latest steps: - uses: actions/checkout@v7 with: { fetch-depth: 0 } - uses: actions/setup-python@v7 with: { python-version: \"3.11\" } - run: pip install \"git+https://github.com/groundtruth-code-review/groundtruth-code-review.git\" ruff - run: ruff check --output-format sarif -o ruff.sarif . || true - name: Run Groundtruth with SARIF env: ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }} run: | groundtruth review \\ --repo . \\ --base \"origin/${{ github.base_ref }}\" \\ --head HEAD \\ --sarif ruff.sarif \\ --fail-on high \\ --format text Findings inside changed hunks from ruff.sarif enter the quality gate as proven findings without spending a skeptic LLM call. See Proofs & SARIF for mypy , tsc , semgrep , and golangci-lint examples."
  },
  {
    "title": "GitLab CI",
    "section": "Integrations",
    "url": "guide/integrations.html#gitlab-ci",
    "group": "Production",
    "snippet": "Add this job to .gitlab-ci.yml . Set ANTHROPIC_API_KEY in GitLab CI/CD variables for the example model, or choose another provider and set…",
    "content": "Add this job to .gitlab-ci.yml . Set ANTHROPIC_API_KEY in GitLab CI/CD variables for the example model, or choose another provider and set its key. groundtruth-review: stage: test image: python:3.11 rules: - if: $CI_PIPELINE_SOURCE == \"merge_request_event\" interruptible: true variables: GIT_DEPTH: 0 GROUNDTRUTH_MODEL: anthropic/claude-sonnet-5 before_script: - pip install --quiet \"git+https://github.com/groundtruth-code-review/groundtruth-code-review.git\" - git clone --depth 1 https://github.com/groundtruth-code-review/groundtruth-code-review.git /tmp/groundtruth script: - python3 /tmp/groundtruth/adapters/gitlab/publish.py CI_JOB_TOKEN cannot post MR notes. Create a project access token with the api scope and store it as a masked, protected variable named GROUNDTRUTH_GITLAB_TOKEN . Enable auto-cancel redundant pipelines in project CI/CD settings so interruptible: true prevents push races. GIT_DEPTH: 0 ensures CI_MERGE_REQUEST_DIFF_BASE_SHA and CI_COMMIT_SHA are both available locally. Findings post as positioned merge-request discussions; the summary is a merge-request note updated in place."
  },
  {
    "title": "Bitbucket Cloud",
    "section": "Integrations",
    "url": "guide/integrations.html#bitbucket-cloud",
    "group": "Production",
    "snippet": "Add this step to bitbucket-pipelines.yml . Set ANTHROPIC_API_KEY as a secured repository variable for the example model, or choose another…",
    "content": "Add this step to bitbucket-pipelines.yml . Set ANTHROPIC_API_KEY as a secured repository variable for the example model, or choose another provider and set its key. pipelines: pull-requests: '**': - step: name: Groundtruth review image: python:3.11 clone: depth: full script: - git fetch origin \"$BITBUCKET_PR_DESTINATION_BRANCH\" - pip install --quiet \"git+https://github.com/groundtruth-code-review/groundtruth-code-review.git\" - git clone --depth 1 https://github.com/groundtruth-code-review/groundtruth-code-review.git /tmp/groundtruth - export GROUNDTRUTH_MODEL=anthropic/claude-sonnet-5 - python3 /tmp/groundtruth/adapters/bitbucket_cloud/publish.py Pipelines passes the target as a branch name rather than a SHA, so git fetch origin \"$BITBUCKET_PR_DESTINATION_BRANCH\" fetches the base ref before reviewing. Set GROUNDTRUTH_BITBUCKET_USER and GROUNDTRUTH_BITBUCKET_APP_PASSWORD as secured repository variables. Bitbucket Pipelines has no concurrency-group cancellation; the summary fingerprint marker prevents duplicate posts on subsequent pushes."
  },
  {
    "title": "Kubernetes, Tekton, Argo, Jenkins (air-gapped container)",
    "section": "Integrations",
    "url": "guide/integrations.html#kubernetes-tekton-argo-jenkins-air-gapped-container",
    "group": "Production",
    "snippet": "Build the current checkout with docker build -t groundtruth-review:local . and make the image available to your runner. In a cluster…",
    "content": "Build the current checkout with docker build -t groundtruth-review:local . and make the image available to your runner. In a cluster, replace the local tag below with your registry tag and mount the checkout at /workspace . image: groundtruth-review:local args: [\"review\", \"--repo\", \"/workspace\", \"--base\", \"origin/main\", \"--format\", \"json\"] env: - name: ANTHROPIC_API_KEY valueFrom: secretKeyRef: { name: groundtruth, key: api-key } The image includes git and ripgrep , pre-bakes 15 Tree-sitter grammars for air-gapped clusters, configures git safe.directory '*' , and runs as unprivileged user reviewer ( uid 10001 ). Its multi-stage Dockerfile installs a wheel built only after ruff , all package/adapter tests, and the offline eval suite pass."
  },
  {
    "title": "What every adapter shares",
    "section": "Integrations",
    "url": "guide/integrations.html#what-every-adapter-shares",
    "group": "Production",
    "snippet": "One JSON stdout contract. Adapters invoke groundtruth review --format json as a subprocess and never import Python internals. Transient…",
    "content": "One JSON stdout contract. Adapters invoke groundtruth review --format json as a subprocess and never import Python internals. Transient HTTP retries. All three adapters share urlopen_with_retry in adapters/common.py , retrying HTTP 429 and 5xx responses with Retry-After and exponential backoff + jitter. Graceful placement fallback. If a single inline comment cannot be placed (for example, a force-push race moved line numbers), that comment logs a warning while the summary comment and remaining findings still post."
  },
  {
    "title": "Security & trust model",
    "section": "Guide",
    "url": "guide/security.html",
    "group": "Production",
    "snippet": "Code review bots run in CI with access to provider API keys and repository write tokens while reading diffs authored by untrusted…",
    "popular": 0
  },
  {
    "title": "The untrusted-PR threat model",
    "section": "Security & trust model",
    "url": "guide/security.html#the-untrusted-pr-threat-model",
    "group": "Production",
    "snippet": "When a pull request comes from a fork — especially on workflows using pull_request_target so the job can post comments back to the PR —…",
    "content": "When a pull request comes from a fork — especially on workflows using pull_request_target so the job can post comments back to the PR — the PR author controls the diff, .groundtruth.yml , .groundtruth-rules.md , and every script or build tool inside the checked-out branch, while your CI environment holds live LLM API keys and SCM tokens. Groundtruth treats everything inside the PR’s head commit as untrusted input and isolates secrets, endpoints, and execution away from it."
  },
  {
    "title": "Config & rules loaded from --base by default",
    "section": "Security & trust model",
    "url": "guide/security.html#config-rules-loaded-from-base-by-default",
    "group": "Production",
    "snippet": "cli.py reads both .groundtruth.yml and .groundtruth-rules.md from --base via git show <base>:... unless you explicitly pass --config or…",
    "content": "cli.py reads both .groundtruth.yml and .groundtruth-rules.md from --base via git show <base>:... unless you explicitly pass --config or --config-from-head . Because the PR cannot modify the base branch, an untrusted contributor cannot: Inject prompt-override instructions into .groundtruth-rules.md (e.g., telling the reviewer to ignore security issues in a backdoored file). Lower min_confidence , disable proofs , or add exclude_paths to hide malicious files from review. Raise max_cost_per_run or crank up max_tokens to run up your API bill. Use --config-from-head only when testing your own local config changes before they land on main ."
  },
  {
    "title": "API keys and endpoints are env-only",
    "section": "Security & trust model",
    "url": "guide/security.html#api-keys-and-endpoints-are-env-only",
    "group": "Production",
    "snippet": "src/groundtruth_review/config.py enforces two hard invariants on .groundtruth.yml : No keys in config. Any string matching common key…",
    "content": "src/groundtruth_review/config.py enforces two hard invariants on .groundtruth.yml : No keys in config. Any string matching common key prefixes ( sk-... ) or opaque 32+ character tokens causes ConfigError at startup, naming the offending field so secrets are never accidentally committed. No endpoints in config. Keys that control request destinations ( llm_base_url , base_url , api_base , verify_base_url , summary_base_url ) are rejected by name. An endpoint decides where your Authorization or x-api-key header is transmitted; only the runner’s environment ( GROUNDTRUTH_BASE_URL , GROUNDTRUTH_VERIFY_BASE_URL , GROUNDTRUTH_SUMMARY_BASE_URL ) or CLI flags can set it. Strict parameter allowlist. model_params accepts only temperature (0–2), top_p (0–1), and max_tokens (1–65,536), and rejects stream — preventing extra HTTP headers or arbitrary client kwargs from being smuggled through YAML."
  },
  {
    "title": "Zero execution of PR code",
    "section": "Security & trust model",
    "url": "guide/security.html#zero-execution-of-pr-code",
    "group": "Production",
    "snippet": "Groundtruth never executes code from the repository : It invokes only git (for diffs and git show ) and optionally rg (for text search).…",
    "content": "Groundtruth never executes code from the repository : It invokes only git (for diffs and git show ) and optionally rg (for text search). AST chunking and deterministic proofs parse syntax trees in memory with Tree-sitter; nothing is imported or evaluated. If you want linter checks, run your linter in a separate sandboxed CI step (with no LLM secrets in its environment) and pass its SARIF JSON file to Groundtruth via --sarif ."
  },
  {
    "title": "Prompt-injection and output boundaries",
    "section": "Security & trust model",
    "url": "guide/security.html#prompt-injection-and-output-boundaries",
    "group": "Production",
    "snippet": "Even if malicious comments or strings in a diff attempt prompt injection against stage 4, structural guards constrain what can reach a…",
    "content": "Even if malicious comments or strings in a diff attempt prompt injection against stage 4, structural guards constrain what can reach a pull request: Stage 4 findings must quote verbatim code inside <diff> and resolve to a line inside a changed hunk (enforced deterministically by hallucination.py ). Stage 6 ( summary.py ) uses a whitelist check ( mentions_only_verified_files ) so summary text naming any file outside the verified set is discarded. Logs go to stderr and findings go to stdout as structured JSON — adapters never eval or shell-interpolate model output."
  },
  {
    "title": "Secret masking in prompts",
    "section": "Security & trust model",
    "url": "guide/security.html#secret-masking-in-prompts",
    "group": "Production",
    "snippet": "Before any model call, mask_secrets in src/groundtruth_review/redact.py replaces recognized secrets in the diff, context, rules and…",
    "content": "Before any model call, mask_secrets in src/groundtruth_review/redact.py replaces recognized secrets in the diff, context, rules and findings with [redacted] : Known formats: keys and tokens from Anthropic, OpenAI, AWS, Google, GitHub, GitLab, Slack, Stripe, SendGrid, npm, PyPI, Hugging Face, Groq and NVIDIA, plus JWTs, bearer tokens, PEM private keys and passwords in URLs. Secret-looking names: values that mix letters and digits, assigned to names containing password , secret , token , api_key , private_key or credential . Findings still work: line numbers never move, and quotes are matched against the same masked code. A hard-coded secret is reported on its line without its value, and any suggested fix containing the placeholder is removed. Masking matches patterns, so keep a dedicated secret scanner in your pipeline for formats it doesn’t know."
  },
  {
    "title": "Secret redaction in logs",
    "section": "Security & trust model",
    "url": "guide/security.html#secret-redaction-in-logs",
    "group": "Production",
    "snippet": "Public repositories expose CI logs to the world, and upstream HTTP errors occasionally echo authentication headers or partial keys. Two…",
    "content": "Public repositories expose CI logs to the world, and upstream HTTP errors occasionally echo authentication headers or partial keys. Two layers protect logs: src/groundtruth_review/redact.py masks sk-* , nvapi-* , GitHub tokens ( ghp_ , gho_ , ghu_ , ghs_ , ghr_ ), AWS keys ( AKIA... ), Bearer <token> , and 32+ character opaque strings with [redacted] , keeping only the first line truncated to 240 characters. src/groundtruth_review/llm/errors.py explicitly scrubs the active api_key via sanitize_error_text before raising or logging LlmAuthError , LlmRateLimitError , or LlmResponseError ."
  },
  {
    "title": "Non-root container & server auth",
    "section": "Security & trust model",
    "url": "guide/security.html#non-root-container-server-auth",
    "group": "Production",
    "snippet": "Unprivileged container user: the runtime stage in Dockerfile drops root privileges to USER reviewer ( uid 10001 ), pre-bakes 15 grammars…",
    "content": "Unprivileged container user: the runtime stage in Dockerfile drops root privileges to USER reviewer ( uid 10001 ), pre-bakes 15 grammars so no network fetches occur at runtime, and sets git safe.directory '*' globally for read-only mounted workspaces. Fail-closed ingest server: the optional server mode API requires GROUNDTRUTH_INGEST_TOKEN verified via constant-time hmac.compare_digest , failing closed with HTTP 503 when unset unless GROUNDTRUTH_ALLOW_UNAUTHENTICATED=1 is explicitly enabled for local dev."
  },
  {
    "title": "Server mode & feedback",
    "section": "Guide",
    "url": "guide/server-mode.html",
    "group": "Production",
    "snippet": "Groundtruth runs completely stateless in CI by default. Server mode is an optional, self-hosted FastAPI + Postgres component for teams…",
    "popular": 0
  },
  {
    "title": "What server mode includes",
    "section": "Server mode & feedback",
    "url": "guide/server-mode.html#what-server-mode-includes",
    "group": "Production",
    "snippet": "Per docs/server-mode-design.md , server mode adds: History and analytics, tested against real Postgres: the ingest API ( POST /reviews )…",
    "content": "Per docs/server-mode-design.md , server mode adds: History and analytics, tested against real Postgres: the ingest API ( POST /reviews ), health probe ( GET /healthz ), per-repo analytics ( GET /stats ), read-only tuning advisories ( GET /recommendations ), and GitHub/GitLab adapter feedback polling ( +1 , -1 , and resolved threads). Human-controlled tuning: recommendations are advisory, and your team decides when .groundtruth.yml changes. When GROUNDTRUTH_INGEST_URL is unset, CI adapters make zero calls to any ingest server."
  },
  {
    "title": "Docker Compose quickstart",
    "section": "Server mode & feedback",
    "url": "guide/server-mode.html#docker-compose-quickstart",
    "group": "Production",
    "snippet": "Start Postgres 16 and the ingest server locally from the repository root: Or install and run the server directly with the optional extra…",
    "content": "Start Postgres 16 and the ingest server locally from the repository root: docker compose -f deploy/docker-compose.yml up Or install and run the server directly with the optional extra: pip install \"groundtruth-review[server] @ git+https://github.com/groundtruth-code-review/groundtruth-code-review.git\" export GROUNDTRUTH_DB_URL=\"postgresql://groundtruth:groundtruth@localhost:5432/groundtruth\" export GROUNDTRUTH_INGEST_TOKEN=\"replace-with-strong-random-token\" groundtruth-server # or: uvicorn groundtruth_review.server.app:app --port 8000 Then configure your CI adapter to report runs to it: env: GROUNDTRUTH_INGEST_URL: https://groundtruth-ingest.internal.example/reviews GROUNDTRUTH_INGEST_TOKEN: ${{ secrets.GROUNDTRUTH_INGEST_TOKEN }}"
  },
  {
    "title": "HTTP API reference",
    "section": "Server mode & feedback",
    "url": "guide/server-mode.html#http-api-reference",
    "group": "Production",
    "snippet": "Endpoint Auth Behavior GET /healthz None Runs SELECT 1 against Postgres; returns 200 {\"status\": \"ok\"} or 503 if the database is…",
    "content": "Endpoint Auth Behavior GET /healthz None Runs SELECT 1 against Postgres; returns 200 {\"status\": \"ok\"} or 503 if the database is unreachable. POST /reviews Bearer token Stores the CLI JSON payload + adapter feedback array. Upserts idempotently by (platform, repo, head_sha) . GET /stats?repo=owner/name&days=30 Bearer token Returns review totals, cost sums, per-category posted/dropped counts, parser proofs, and feedback counts ( days 1–3650). GET /recommendations?repo=owner/name Bearer token Computes read-only tuning advisories ( days=30 , min_samples=10 , high_fp_threshold=0.4 ), reporting insufficient_data , action_recommended , or healthy ."
  },
  {
    "title": "Database schema",
    "section": "Server mode & feedback",
    "url": "guide/server-mode.html#database-schema",
    "group": "Production",
    "snippet": "src/groundtruth_review/server/schema.sql applies idempotently at startup via init_db() and maintains three tables: Table Key Columns &…",
    "content": "src/groundtruth_review/server/schema.sql applies idempotently at startup via init_db() and maintains three tables: Table Key Columns & Purpose reviews One row per run keyed by unique (platform, repo, head_sha) : models, timestamps, review_incomplete , call/failure counts, estimated_cost_usd , and full raw_outcome JSONB . findings Every candidate the gate evaluated (posted or dropped): fingerprint , file , line , category , severity , confidence , posted , dropped_at , dropped_reason , and proof . feedback Latest reaction/resolution count per (finding_id, kind, source) (e.g. github:-1 , github:+1 , github:resolved ), updated in place on subsequent adapter runs."
  },
  {
    "title": "Production hardening & environment variables",
    "section": "Server mode & feedback",
    "url": "guide/server-mode.html#production-hardening-environment-variables",
    "group": "Production",
    "snippet": "Variable Default What it controls GROUNDTRUTH_DB_URL (or DATABASE_URL ) required Postgres DSN. Fails loudly at startup if unset so a…",
    "content": "Variable Default What it controls GROUNDTRUTH_DB_URL (or DATABASE_URL ) required Postgres DSN. Fails loudly at startup if unset so a server never guesses a local DB. GROUNDTRUTH_INGEST_TOKEN required Bearer token checked with hmac.compare_digest . Protected endpoints fail closed with HTTP 503 when unset. GROUNDTRUTH_ALLOW_UNAUTHENTICATED unset Set to 1 / true / yes only for local development without a token (emits a startup security warning). GROUNDTRUTH_DB_POOL_MIN 1 Minimum connections in psycopg_pool.ConnectionPool (falls back to direct psycopg.connect if pool package is absent). GROUNDTRUTH_DB_POOL_MAX 10 Maximum connections in psycopg_pool.ConnectionPool . GROUNDTRUTH_MAX_BODY_BYTES 5242880 (5 MiB) Enforced by RequestHardeningMiddleware on both Content-Length and chunked bodies; returns HTTP 413 when exceeded. Every HTTP request emits one structured single-line JSON access log entry ( timestamp , method , path , status , duration_ms , plus repo and review_id on ingest) without logging Authorization headers or tokens."
  },
  {
    "title": "How human-in-the-loop tuning works",
    "section": "Server mode & feedback",
    "url": "guide/server-mode.html#how-human-in-the-loop-tuning-works",
    "group": "Production",
    "snippet": "On GitHub and GitLab, each inline comment carries a hidden marker ( <!-- groundtruth-review:finding <fp> --> ). On the next push, the…",
    "content": "On GitHub and GitLab, each inline comment carries a hidden marker ( <!-- groundtruth-review:finding <fp> --> ). On the next push, the adapter reads thumbs-up ( +1 ), thumbs-down ( -1 ), and resolved threads on earlier comments and posts those counts alongside the new review JSON. (Bitbucket Cloud does not expose comment reactions.) Once a repository accumulates at least min_samples findings in a category, GET /recommendations flags categories whose thumbs-down rate exceeds high_fp_threshold and suggests raising min_confidence or narrowing dimensions . Configuration is never mutated automatically — your team stays in control of every change to .groundtruth.yml ."
  },
  {
    "title": "Troubleshooting",
    "section": "Guide",
    "url": "guide/troubleshooting.html",
    "group": "Reference",
    "snippet": "Each entry below is a real message or status code from the codebase, with what actually causes it and how to fix it.",
    "popular": 1
  },
  {
    "title": "“No findings survived the quality gate”",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#no-findings-survived-the-quality-gate",
    "group": "Reference",
    "snippet": "Often correct — a clean diff should produce silence. To tell a clean diff from a threshold issue, run with --format text and read the drop…",
    "content": "Often correct — a clean diff should produce silence. To tell a clean diff from a threshold issue, run with --format text and read the drop breakdown: No findings survived the quality gate — 4 dropped (3 low confidence, 1 hallucination). Stage named What happened What to do (no drops at all) Stage 4 proposed nothing (or all calls failed — check review_incomplete ). Check skipped_files and context_cut with --dry-run --format json . Check file extensions against language support . low confidence Proposed by stage 4, then fell below min_confidence after multiplying by the skeptic’s score. Lower min_confidence toward 0.6 if you want more findings through. hallucination Quoted code did not appear in the diff, source file, or context. Dropped free before paid verification. Nothing — the gate caught a fabricated line. Frequent hits point to a weak stage-4 model. bad location The quote existed, but its line fell outside any changed hunk (even after off-by-few snapping). Nothing — platforms reject inline comments outside diff hunks. dedupe Fingerprint matched a finding already posted on this PR. Nothing — this prevents repeat comments across pushes."
  },
  {
    "title": "Edits to .groundtruth.yml or .groundtruth-rules.md in a PR didn’t apply",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#edits-to-groundtruth-yml-or-groundtruth-rules-md-in-a-pr-didn-t-apply",
    "group": "Reference",
    "snippet": "By design, cli.py loads both .groundtruth.yml and rules_file from --base by default so an untrusted pull request cannot weaken its own…",
    "content": "By design, cli.py loads both .groundtruth.yml and rules_file from --base by default so an untrusted pull request cannot weaken its own review gate. Changes take effect once merged to the base branch. When testing config changes locally before merging, pass --config-from-head (or --config path/to/file.yml )."
  },
  {
    "title": "“WARNING: all N review call(s) failed” / HTTP retries",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#warning-all-n-review-call-s-failed-http-retries",
    "group": "Reference",
    "snippet": "Groundtruth’s native httpx client retries 429 , 500 , 502 , 503 , 504 , and transient connection/timeout errors with Retry-After +…",
    "content": "Groundtruth’s native httpx client retries 429 , 500 , 502 , 503 , 504 , and transient connection/timeout errors with Retry-After + exponential backoff + jitter (default 3 retries). If every stage-4 call still fails, Groundtruth sets review_incomplete: true and prints a warning rather than pretending the diff is clean. Check the error line on stderr for auth ( 401 / 403 ), rate limits ( 429 ), or malformed model ids, and pass --fail-on-incomplete if CI should fail red when the LLM is unreachable."
  },
  {
    "title": "CI job exits with code 2",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#ci-job-exits-with-code-2",
    "group": "Reference",
    "snippet": "Exit code 2 is an intentional policy failure triggered after printing JSON and posting PR comments, caused by either --fail-on <severity>…",
    "content": "Exit code 2 is an intentional policy failure triggered after printing JSON and posting PR comments, caused by either --fail-on <severity> (at least one verified finding met or exceeded the threshold) or --fail-on-incomplete ( review_incomplete: true ). Actual runtime errors — bad config, git errors, or exceeding max_cost_per_run — exit with code 1 ."
  },
  {
    "title": "“no changes to review” or “git diff ... failed”",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#no-changes-to-review-or-git-diff-failed",
    "group": "Reference",
    "snippet": "Either the branch has no diff against --base (or all changed files matched use_default_excludes / exclude_paths ), or the CI clone is…",
    "content": "Either the branch has no diff against --base (or all changed files matched use_default_excludes / exclude_paths ), or the CI clone is shallow and lacks the base commit. Set fetch-depth: 0 on GitHub, GIT_DEPTH: 0 on GitLab, or clone: depth: full on Bitbucket."
  },
  {
    "title": "“detected dubious ownership” in a container",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#detected-dubious-ownership-in-a-container",
    "group": "Reference",
    "snippet": "Git refusing to read a workspace owned by a different host UID. The official container image sets git config --system --add safe.directory…",
    "content": "Git refusing to read a workspace owned by a different host UID. The official container image sets git config --system --add safe.directory '*' . If you build a custom image running as a non-root user, include that same configuration."
  },
  {
    "title": "Air-gapped CI fails trying to download a Tree-sitter grammar",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#air-gapped-ci-fails-trying-to-download-a-tree-sitter-grammar",
    "group": "Reference",
    "snippet": "tree_sitter_language_pack fetches uncached grammars on first parse when network access exists. In offline or air-gapped CI, use the…",
    "content": "tree_sitter_language_pack fetches uncached grammars on first parse when network access exists. In offline or air-gapped CI, use the current container build , which pre-bakes 15 grammars for the reviewer user, or pre-populate the cache during your image build."
  },
  {
    "title": "“looks like it contains a live API key”",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#looks-like-it-contains-a-live-api-key",
    "group": "Reference",
    "snippet": "A ConfigError naming the field. config.py refuses to load any YAML containing key-shaped values ( sk-... or 32+ char tokens). Move the…",
    "content": "A ConfigError naming the field. config.py refuses to load any YAML containing key-shaped values ( sk-... or 32+ char tokens). Move the credential to its environment variable ( ANTHROPIC_API_KEY , OPENAI_API_KEY , etc.)."
  },
  {
    "title": "“would set where your API key is sent”",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#would-set-where-your-api-key-is-sent",
    "group": "Reference",
    "snippet": "A ConfigError : .groundtruth.yml includes an endpoint key ( llm_base_url , base_url , api_base , verify_base_url , or summary_base_url ).…",
    "content": "A ConfigError : .groundtruth.yml includes an endpoint key ( llm_base_url , base_url , api_base , verify_base_url , or summary_base_url ). Endpoints are rejected in repo YAML for security; move them to GROUNDTRUTH_BASE_URL in your runner environment or --base-url on the CLI."
  },
  {
    "title": "Review calls fail with a reasoning model or HTTP 400",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#review-calls-fail-with-a-reasoning-model-or-http-400",
    "group": "Reference",
    "snippet": "LlmClient adapts common HTTP 400 parameter incompatibilities automatically (such as swapping max_tokens to max_completion_tokens or…",
    "content": "LlmClient adapts common HTTP 400 parameter incompatibilities automatically (such as swapping max_tokens to max_completion_tokens or dropping unsupported temperature / top_p / response_format ). If a reasoning model still returns truncated JSON, it is exhausting max_tokens while thinking — raise max_tokens (e.g., 16384 ) in model_params and set temperature: 1 if required by the model."
  },
  {
    "title": "“is sent to NVIDIA’s API catalog but is not prefixed ‘nvidia_nim/’”",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#is-sent-to-nvidia-s-api-catalog-but-is-not-prefixed-nvidia-nim",
    "group": "Reference",
    "snippet": "NVIDIA catalog ids already include a vendor segment (such as openai/gpt-oss-20b or moonshotai/kimi-k3 ). Without nvidia_nim/ in front of…",
    "content": "NVIDIA catalog ids already include a vendor segment (such as openai/gpt-oss-20b or moonshotai/kimi-k3 ). Without nvidia_nim/ in front of the full id, Groundtruth routes the first segment as the provider. Prefix the full id ( nvidia_nim/moonshotai/kimi-k3 ), set GROUNDTRUTH_BASE_URL=https://integrate.api.nvidia.com/v1 , and use NVIDIA_NIM_API_KEY (or NVIDIA_API_KEY )."
  },
  {
    "title": "“estimated cost ... exceeds max_cost_per_run”",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#estimated-cost-exceeds-max-cost-per-run",
    "group": "Reference",
    "snippet": "The pre-flight check stopped before exceeding your USD ceiling. Because the number of skeptic calls is only known after stage 4 returns…",
    "content": "The pre-flight check stopped before exceeding your USD ceiling. Because the number of skeptic calls is only known after stage 4 returns candidates, the ceiling is re-checked before stage 4 and again before stage 5. (If stage 6 would cross it, the summary is skipped rather than discarding already-verified findings.) Raise max_cost_per_run , split cheap verifier models, or inspect tokens with --dry-run ."
  },
  {
    "title": "GitHub Enterprise Server comments or auto-resolve fail",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#github-enterprise-server-comments-or-auto-resolve-fail",
    "group": "Reference",
    "snippet": "Make sure GITHUB_API_URL is set to your GHES REST base (for example https://github.example.com/api/v3 ). adapters/github/publish.py…",
    "content": "Make sure GITHUB_API_URL is set to your GHES REST base (for example https://github.example.com/api/v3 ). adapters/github/publish.py automatically derives the GraphQL URL ( https://github.example.com/api/graphql ) for thread resolution when GITHUB_API_URL ends in /api/v3 ."
  },
  {
    "title": "GitLab runs clean and posts nothing",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#gitlab-runs-clean-and-posts-nothing",
    "group": "Reference",
    "snippet": "CI_JOB_TOKEN cannot post merge-request notes. Create a project access token with the api scope and export it as GROUNDTRUTH_GITLAB_TOKEN .",
    "content": "CI_JOB_TOKEN cannot post merge-request notes. Create a project access token with the api scope and export it as GROUNDTRUTH_GITLAB_TOKEN ."
  },
  {
    "title": "A finding posted in summary, but no inline comment appeared",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#a-finding-posted-in-summary-but-no-inline-comment-appeared",
    "group": "Reference",
    "snippet": "Usually a force-push race or a diff line the platform API rejected as outside its hunk context. The adapter logs a warning and still posts…",
    "content": "Usually a force-push race or a diff line the platform API rejected as outside its hunk context. The adapter logs a warning and still posts the summary comment and remaining findings."
  },
  {
    "title": "Ingest server returns HTTP 413, 503, or 401",
    "section": "Troubleshooting",
    "url": "guide/troubleshooting.html#ingest-server-returns-http-413-503-or-401",
    "group": "Reference",
    "snippet": "HTTP 503 on /reviews , /stats , or /recommendations : GROUNDTRUTH_INGEST_TOKEN is unset and the server failed closed. Set the token (or…",
    "content": "HTTP 503 on /reviews , /stats , or /recommendations : GROUNDTRUTH_INGEST_TOKEN is unset and the server failed closed. Set the token (or GROUNDTRUTH_ALLOW_UNAUTHENTICATED=1 for local dev only). HTTP 503 on /healthz : Postgres is unreachable or GROUNDTRUTH_DB_URL is misconfigured. HTTP 401 : missing or mismatched Authorization: Bearer <token> header. HTTP 413 : payload exceeded GROUNDTRUTH_MAX_BODY_BYTES (default 5242880 bytes / 5 MiB). Raise the limit if ingesting unusually large PR outcomes."
  },
  {
    "title": "FAQ",
    "section": "Guide",
    "url": "guide/faq.html",
    "group": "Reference",
    "snippet": "Answers on how Groundtruth compares, model choice, prompt caching, incremental reviews, SARIF and production readiness.",
    "popular": 0
  },
  {
    "title": "How does Groundtruth compare to CodeRabbit and Qodo?",
    "section": "FAQ",
    "url": "guide/faq.html#how-does-groundtruth-compare-to-coderabbit-and-qodo",
    "group": "Reference",
    "snippet": "Groundtruth is built around evidence and ownership. The comparison section links each tool’s own architecture notes. Repeatable context…",
    "content": "Groundtruth is built around evidence and ownership. The comparison section links each tool’s own architecture notes. Repeatable context: Tree-sitter and caller search select the code by fixed rules across 18 file extensions, following callers up to three steps. The same diff gives the same context. CodeRabbit and Qodo describe agents that decide what to explore. Evidence before posting: Groundtruth proves structural breaks from syntax trees (Python, TS/JS, Go), accepts --sarif reports from your own CI steps, and puts every LLM claim through quote grounding, line-in-diff checks and a skeptic pass that can use a different provider. CodeRabbit describes running linters and checks in an isolated sandbox. Groundtruth reaches its verdict by parsing, so PR code is never executed. Ownership: Groundtruth is MIT-licensed, runs in your CI with your own key and no per-seat fee, and works offline with Ollama."
  },
  {
    "title": "Why is there no litellm or LLM gateway library?",
    "section": "FAQ",
    "url": "guide/faq.html#why-is-there-no-litellm-or-llm-gateway-library",
    "group": "Reference",
    "snippet": "Groundtruth calls the Anthropic Messages API and OpenAI-compatible Chat Completions directly with httpx . It handles caching and…",
    "content": "Groundtruth calls the Anthropic Messages API and OpenAI-compatible Chat Completions directly with httpx . It handles caching and provider-specific options in the client. To use an existing LiteLLM proxy or another compatible gateway, set GROUNDTRUTH_BASE_URL . A dry run estimates cost locally without calling a model, though Tree-sitter may download a missing grammar on first use."
  },
  {
    "title": "How much does Anthropic prompt caching save?",
    "section": "FAQ",
    "url": "guide/faq.html#how-much-does-anthropic-prompt-caching-save",
    "group": "Reference",
    "snippet": "When using anthropic/... or claude-... models, Groundtruth marks the system prompt (which includes .groundtruth-rules.md ) and shared…",
    "content": "When using anthropic/... or claude-... models, Groundtruth marks the system prompt (which includes .groundtruth-rules.md ) and shared context blocks with cache_control: {\"type\": \"ephemeral\"} . On multi-file PRs and multi-finding skeptic passes, cached prefix reads are billed at roughly 10% of standard input token rates in Anthropic’s pricing (e.g. $0.30/1M vs $3.00/1M on Claude Sonnet), and Groundtruth reports the exact actual_cached_tokens and actual_cost_usd in JSON output."
  },
  {
    "title": "How does incremental --since behave on rebases or force-pushes?",
    "section": "FAQ",
    "url": "guide/faq.html#how-does-incremental-since-behave-on-rebases-or-force-pushes",
    "group": "Reference",
    "snippet": "Adapters record the last reviewed commit SHA in a hidden marker inside the summary comment ( <!-- groundtruth-review:last-sha ... --> ).…",
    "content": "Adapters record the last reviewed commit SHA in a hidden marker inside the summary comment ( <!-- groundtruth-review:last-sha ... --> ). On the next push with incremental mode enabled, Groundtruth runs git merge-base --is-ancestor <since> <head> . If the previous SHA is still an ancestor of the new head, it diffs only <since>..<head> so already-reviewed commits aren’t re-billed; if the author rebased or force-pushed and rewrote history, it automatically falls back to the full PR diff ( --base...--head )."
  },
  {
    "title": "Why pass --sarif instead of just letting linters post in CI?",
    "section": "FAQ",
    "url": "guide/faq.html#why-pass-sarif-instead-of-just-letting-linters-post-in-ci",
    "group": "Reference",
    "snippet": "Raw linters report across the whole repository or spam CI logs, and separate PR comments lack deduplication against AI findings. Passing…",
    "content": "Raw linters report across the whole repository or spam CI logs, and separate PR comments lack deduplication against AI findings. Passing --sarif filters analyzer output strictly to the PR’s changed hunks, grounds lines, deduplicates by fingerprint alongside AI and AST-proof findings, and presents one unified, severity-ranked review."
  },
  {
    "title": "Does it block merges?",
    "section": "FAQ",
    "url": "guide/faq.html#does-it-block-merges",
    "group": "Reference",
    "snippet": "By default, no — it posts comments and exits 0 . Pass --fail-on <severity> ( high , medium , low , info ) or --fail-on-incomplete to exit…",
    "content": "By default, no — it posts comments and exits 0 . Pass --fail-on <severity> ( high , medium , low , info ) or --fail-on-incomplete to exit with code 2 after printing JSON and posting comments. Runtime errors exit 1 ."
  },
  {
    "title": "Will it work on a monorepo or a 200-file pull request?",
    "section": "FAQ",
    "url": "guide/faq.html#will-it-work-on-a-monorepo-or-a-200-file-pull-request",
    "group": "Reference",
    "snippet": "Yes. Review cost scales with the number of changed files and hunks, not repository size. Caller search skips node_modules , vendor , build…",
    "content": "Yes. Review cost scales with the number of changed files and hunks, not repository size. Caller search skips node_modules , vendor , build artifacts, and files over 2 MB. On huge PRs, stage 4 reviews one file (or hunk group) per call in bounded parallel ( max_concurrency ) so the 50th file gets the same attention as the 1st, while max_cost_per_run enforces a hard dollar ceiling."
  },
  {
    "title": "Does it re-comment on every push?",
    "section": "FAQ",
    "url": "guide/faq.html#does-it-re-comment-on-every-push",
    "group": "Reference",
    "snippet": "No. Every finding receives a SHA-1 fingerprint built from its file path, a narrow 2-line window of added code around its line, its…",
    "content": "No. Every finding receives a SHA-1 fingerprint built from its file path, a narrow 2-line window of added code around its line, its category, and its quoted code — deliberately excluding the model’s prose wording so rephrasing never creates duplicates. Posted fingerprints travel in the summary comment and are filtered out before stage-5 verification on subsequent pushes."
  },
  {
    "title": "What happens if I push twice quickly?",
    "section": "FAQ",
    "url": "guide/faq.html#what-happens-if-i-push-twice-quickly",
    "group": "Reference",
    "snippet": "Without job cancellation, two runs can read the same summary comment before either writes back, letting the second overwrite the first’s…",
    "content": "Without job cancellation, two runs can read the same summary comment before either writes back, letting the second overwrite the first’s newly added fingerprints. On GitHub, use concurrency: cancel-in-progress: true ; on GitLab, set interruptible: true with project auto-cancel enabled. Bitbucket Cloud lacks cancellation, so fingerprint markers alone mitigate duplicates there."
  },
  {
    "title": "Does it ever post a finding without asking a second model?",
    "section": "FAQ",
    "url": "guide/faq.html#does-it-ever-post-a-finding-without-asking-a-second-model",
    "group": "Reference",
    "snippet": "Yes, for deterministic Tree-sitter AST proofs (signature breaks and deleted symbols in Python, TypeScript/JavaScript, and Go) and external…",
    "content": "Yes, for deterministic Tree-sitter AST proofs (signature breaks and deleted symbols in Python, TypeScript/JavaScript, and Go) and external static-analyzer results ingested via --sarif . Both still pass quote grounding, diff-hunk location, and dedupe checks. Every LLM-proposed finding goes through the skeptic pass."
  },
  {
    "title": "Can I run it with zero API cost?",
    "section": "FAQ",
    "url": "guide/faq.html#can-i-run-it-with-zero-api-cost",
    "group": "Reference",
    "snippet": "Yes. Set model: ollama/<model> and run Ollama locally. Every call stays on your machine with no API key and zero spend; review quality…",
    "content": "Yes. Set model: ollama/<model> and run Ollama locally. Every call stays on your machine with no API key and zero spend; review quality then depends on the local model you run."
  },
  {
    "title": "Why no vector database?",
    "section": "FAQ",
    "url": "guide/faq.html#why-no-vector-database",
    "group": "Reference",
    "snippet": "Similarity retrieval guesses at relevance and pulls plausible-looking unrelated snippets that lead models into confident false positives.…",
    "content": "Similarity retrieval guesses at relevance and pulls plausible-looking unrelated snippets that lead models into confident false positives. Parsing enclosing functions with Tree-sitter and searching exact callers/callees is deterministic, debuggable with --dry-run , and free. It also means Groundtruth never uploads your repository to a remote index."
  },
  {
    "title": "Which model and verifier should I use?",
    "section": "FAQ",
    "url": "guide/faq.html#which-model-and-verifier-should-i-use",
    "group": "Reference",
    "snippet": "Put your strongest reasoning/coding model on stage 4 ( model ), because a bug never proposed cannot be recovered downstream. Once you see…",
    "content": "Put your strongest reasoning/coding model on stage 4 ( model ), because a bug never proposed cannot be recovered downstream. Once you see your bill, split verify_model and summary_model onto a fast, cheap model from a different provider (for example, Claude proposing and GPT-4o-mini verifying) so the skeptic does not share the proposer’s training blind spots."
  },
  {
    "title": "Can one model review code written by another?",
    "section": "FAQ",
    "url": "guide/faq.html#can-one-model-review-code-written-by-another",
    "group": "Reference",
    "snippet": "Yes. Groundtruth reviews the diff, so it works with any coding assistant. Write with Gemini Helium and review with Claude Opus 5.6, or…",
    "content": "Yes. Groundtruth reviews the diff, so it works with any coding assistant. Write with Gemini Helium and review with Claude Opus 5.6, or reverse the roles by changing model . A reviewer that didn’t write the code brings different training to it, and verify_model can add a third. See Review with a different model ."
  },
  {
    "title": "What can I use today?",
    "section": "FAQ",
    "url": "guide/faq.html#what-can-i-use-today",
    "group": "Reference",
    "snippet": "The full seven-stage pipeline, AST proofs, SARIF ingestion, adapters for GitHub, GitLab and Bitbucket Cloud, and the optional Postgres…",
    "content": "The full seven-stage pipeline, AST proofs, SARIF ingestion, adapters for GitHub, GitLab and Bitbucket Cloud, and the optional Postgres history server. Each is covered by automated tests, and labeled evaluation cases guard review behavior. Version 0.1 installs from source. Start with one repository, look at a --dry-run , then tune min_confidence as you roll out."
  },
  {
    "title": "What is on the roadmap?",
    "section": "FAQ",
    "url": "guide/faq.html#what-is-on-the-roadmap",
    "group": "Reference",
    "snippet": "A webhook receiver for Bitbucket Data Center, designed in docs/server-mode-design.md , and a PyPI package.",
    "content": "A webhook receiver for Bitbucket Data Center, designed in docs/server-mode-design.md , and a PyPI package."
  }
];

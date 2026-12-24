"""Record the review shown in the product video.

Puts the sample app in a temporary git repo, then runs Groundtruth's own pipeline
and GitHub publisher on it twice: once on the pull request, once after the fix.
The model's replies are written by hand below and GitHub is kept in memory.

sample/ is code from a household finance app, cut down, with paths renamed. The
two transfer flag bugs are the app's own. The pull request is reconstructed, and
its new required `source` argument was added for the demo. The app's database and
rule engine are small stand-ins.

    python demo/record_run.py    # writes demo/run.js
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import httpx  # noqa: E402

from adapters.github import publish  # noqa: E402
from groundtruth_review import cli  # noqa: E402
from groundtruth_review.config import Config  # noqa: E402
from groundtruth_review.context_engine import engine  # noqa: E402
from groundtruth_review.llm.client import LlmClient  # noqa: E402

MODEL = "anthropic/claude-opus-5-6"

SAMPLE = HERE / "sample"


def layer(name: str) -> dict[str, str]:
    root = SAMPLE / name
    return {str(p.relative_to(root)): p.read_text() for p in sorted(root.rglob("*.py"))}


BASE, CHANGE, FIX = layer("base"), layer("change"), layer("fix")
VAULT = "app/vault_api.py"

# The fix, without its change to the second UPDATE.
HALF_FIX = {
    **FIX,
    VAULT: FIX[VAULT].replace(
        " " * 24 + "is_transfer = CASE WHEN ? = 1 OR transfer_pair_id IS NOT NULL THEN 1 ELSE 0 END,\n", ""
    ).replace('(cat_id, result["is_transfer"], tx_id', "(cat_id, tx_id"),
}

STUCK = "Correcting a payment never clears its transfer flag"
SIBLINGS = "Other payments from the same merchant keep the old transfer flag"
INJECTION = "SQL injection through the f-string in the UPDATE"
SWALLOWED = "Failed updates are silently ignored"


def finding(quote: str, category: str, confidence: float, title: str, explanation: str) -> dict:
    lines = CHANGE[VAULT].splitlines()
    start = next(i for i, text in enumerate(lines) if text.startswith("def confirm_review_items"))
    # A quote that isn't in the file gets a made-up line number, as a model would give it.
    line = next((i for i, text in enumerate(lines, 1) if i > start and quote in text), start + 40)
    return {
        "file": VAULT, "line": line, "category": category, "severity": "high", "confidence": confidence,
        "title": title, "explanation": explanation, "suggested_fix": None,
        "quoted_code": lines[line - 1] if quote in lines[line - 1] else quote,
    }


FINDINGS = [
    finding(
        "result = categorize_transaction_and_compile_rule(", "correctness", 0.96, STUCK,
        "The UPDATE it calls can set is_transfer to 1 but never back to 0, so a corrected payment "
        "still counts as a transfer.",
    ),
    finding(
        "SET category_id = ?, categorized_by", "correctness", 0.94, SIBLINGS,
        "This second UPDATE changes their category and leaves is_transfer as it was.",
    ),
    finding("IN ({placeholders})", "security", 0.8, INJECTION, "The query is built with an f-string."),
    finding("except Exception: pass", "correctness", 0.85, SWALLOWED, "Errors are caught and dropped."),
]
VERDICTS = {
    STUCK: (True, 0.96, "The CASE has no branch that writes 0."),
    SIBLINGS: (True, 0.95, "is_transfer is missing from the SET list."),
    INJECTION: (False, 0.95, "The f-string only inserts \"?\" marks. Every value is a parameter."),
}
SUMMARY = (
    "Corrected payments keep their transfer flag in two separate updates, "
    "and the assistant still calls the old function signature."
)

# Three rent payments the AI filed as transfers. The user corrects the first on
# the review screen, and the app applies it to the other two.
TRY_IT = """
import json
from app.config import AppConfig
from app.db import FinanceDatabase
from app import assistant, vault_api
db = FinanceDatabase()
db.conn.executescript('''
CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT);
INSERT INTO categories VALUES (1, 'Transfers & CC Payments'), (2, 'Housing & Rent');
CREATE TABLE transactions (id INTEGER PRIMARY KEY, date TEXT, amount_cents INT, merchant_raw TEXT,
  merchant_clean TEXT, category_id INT, categorized_by TEXT, confidence REAL, needs_review INT,
  review_reason TEXT, suggested_rule_pattern TEXT, is_transfer INT, transfer_pair_id TEXT, updated_at TEXT);
''')
for month in ("09", "10", "11"):
    db.conn.execute(
        "INSERT INTO transactions (date, amount_cents, merchant_raw, merchant_clean, category_id,"
        " categorized_by, confidence, needs_review, review_reason, is_transfer)"
        " VALUES (?, -185000, 'OAK STREET PROPERTIES', 'Oak Street Properties', 1, 'llm', 0.8, 1,"
        " 'claude_suggestion', 1)", (f"2026-{month}-01",))
saved = vault_api.confirm_review_items(db, AppConfig(), [{"id": 1, "category": "Housing & Rent"}])
try:
    action = {"tx_id": 1, "category": "Housing & Rent", "create_rule": False}
    assistant.run_action("categorize", action, db, AppConfig())
    error = None
except TypeError as exc:
    error = str(exc)
categories = [r[0] for r in db.conn.execute(
    "SELECT c.name FROM transactions t JOIN categories c ON c.id = t.category_id")]
print(json.dumps({"confirmed": saved["confirmed"], "categories": categories,
                  "spending": [r[1] for r in db.monthly_spending()], "assistant_error": error}))
"""


def try_it(*layers: dict[str, str]) -> dict:
    """Run the sample app itself and report what the user would see."""
    with tempfile.TemporaryDirectory() as folder:
        for files in layers:
            for name, text in files.items():
                path = Path(folder) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
        done = subprocess.run(
            [sys.executable, "-c", TRY_IT], cwd=folder, check=True, capture_output=True, text=True
        )
    return json.loads(done.stdout)


class MockModel:
    """Answers the real client's HTTP requests with the replies above."""

    fixed = False
    sent: list[str] = []

    @classmethod
    def client(cls) -> LlmClient:
        return LlmClient(model=MODEL, api_key="demo", transport=httpx.MockTransport(cls.answer))

    @classmethod
    def answer(cls, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        prompt = "\n".join(cls._texts([body["system"], body["messages"]]))
        cls.sent.append(prompt)
        return httpx.Response(
            200, json={"content": [{"type": "text", "text": json.dumps(cls._reply(prompt))}], "usage": {}}
        )

    @classmethod
    def _texts(cls, part) -> list[str]:
        if isinstance(part, str):
            return [part]
        values = part if isinstance(part, list) else [part.get("content"), part.get("text")]
        return [text for value in values if value for text in cls._texts(value)]

    @classmethod
    def _reply(cls, prompt: str) -> dict:
        if "writing the summary comment" in prompt:
            return {"summary": SUMMARY}
        if "skeptical staff engineer" in prompt:
            real, confidence, reason = next(
                verdict for title, verdict in VERDICTS.items() if f"Finding: {title}" in prompt
            )
            return {"is_real": real, "is_actionable": real, "confidence": confidence, "reason": reason}
        return {"findings": [] if cls.fixed or f"+++ b/{VAULT}" not in prompt else FINDINGS}


class MemoryGitHub:
    """Just enough of GitHub to receive a review and resolve its threads."""

    def __init__(self) -> None:
        self.summary: dict | None = None
        self.comments: list[dict] = []
        self.resolved: list[str] = []

    def list_issue_comments(self, _pr):
        return [self.summary] if self.summary else []

    def create_issue_comment(self, _pr, body):
        self.summary = {"id": 1, "body": body}

    def update_issue_comment(self, _id, body):
        self.summary = {"id": 1, "body": body}

    def create_pull_review(self, _pr, _commit, payloads):
        for payload in payloads:
            self.comments.append({**payload, "id": 100 + len(self.comments)})

    def list_review_comments(self, _pr):
        return self.comments

    def review_threads_by_comment_id(self, _pr):
        return {
            c["id"]: {
                "thread_id": f"T{c['id']}",
                "path": c["path"],
                "is_resolved": f"T{c['id']}" in self.resolved,
            }
            for c in self.comments
        }

    def resolve_review_thread(self, thread_id):
        self.resolved.append(thread_id)


def git(repo: Path, *args: str) -> str:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    identity = ["-c", "user.name=demo", "-c", "user.email=demo@example.invalid"]
    return subprocess.run(
        ["git", "-C", str(repo), *identity, *args], check=True, capture_output=True, text=True, env=env
    ).stdout.strip()


def commit(repo: Path, files: dict[str, str], message: str) -> str:
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD")


def main() -> None:
    github = MemoryGitHub()
    config = Config(model=MODEL, summary=True)
    recorded: dict = {"files": {"base": BASE, "change": CHANGE, "fix": FIX}, "runs": [],
                      "result": {"before": try_it(BASE, CHANGE),
                                 "first_bug_only": try_it(BASE, CHANGE, HALF_FIX),
                                 "after": try_it(BASE, CHANGE, FIX)},
                      "verdicts": {title: reason for title, (_, _, reason) in VERDICTS.items()}}
    blocks: list = []

    real_build = engine.build_context

    def spy(*args, **kwargs):
        context = real_build(*args, **kwargs)
        blocks[:] = [
            {"label": b.label, "tier": b.tier, "tokens": b.tokens, "text": b.text} for b in context.blocks
        ]
        return context

    cli.build_context = spy

    def review(workspace, base, head, _model, seen, **_):
        outcome = cli.run_review(
            Path(workspace), base, head, config=config,
            llm=MockModel.client(), seen_fingerprints=set(seen),
        )
        return json.loads(cli.render_json(outcome))

    publish.run_groundtruth_review = review
    publish.GitHubClient = lambda **_: github

    with tempfile.TemporaryDirectory() as folder:
        repo = Path(folder) / "app"
        repo.mkdir()
        git(repo, "init", "-q")
        base = commit(repo, BASE, "Finance app")
        event = Path(folder) / "event.json"
        os.environ.update(
            GITHUB_EVENT_PATH=str(event), GH_TOKEN="none",
            GITHUB_REPOSITORY="demo/finance", GITHUB_WORKSPACE=str(repo)
        )
        pushes = ((CHANGE, "Save corrections from the review screen"), (FIX, "Clear the transfer flag"))
        for files, message in pushes:
            head = commit(repo, files, message)
            MockModel.fixed = files is FIX
            event.write_text(json.dumps(
                {"pull_request": {"number": 1, "base": {"sha": base}, "head": {"sha": head}}}
            ))
            before = len(github.comments)
            assert publish.main() == 0
            recorded["runs"].append({
                "commit": message,
                "diff": git(repo, "diff", f"{base}...{head}"),
                "context": list(blocks),
                "summary": github.summary["body"],
                "comments": [c["body"] for c in github.comments[before:]],
                "comment_lines": [f"{c['path']}:{c['line']}" for c in github.comments[before:]],
                "resolved_threads": len(github.resolved),
                "outcome": last_outcome.copy(),
            })
    secret = re.search(r'bank_api_key: str = "(.+)"', BASE["app/config.py"])[1]
    assert MockModel.sent and not any(secret in prompt for prompt in MockModel.sent)
    recorded["sent_config"] = next(
        line for prompt in MockModel.sent for line in prompt.splitlines() if "bank_api_key" in line
    )
    recorded["budget"] = config.context_token_budget
    (HERE / "run.js").write_text("window.RUN = " + json.dumps(recorded, indent=2) + ";\n")


last_outcome: dict = {}


def _keep(outcome: dict, **_) -> None:
    last_outcome.clear()
    last_outcome.update({k: outcome[k] for k in ("findings", "dropped", "model")})


publish.maybe_ingest = _keep

if __name__ == "__main__":
    main()

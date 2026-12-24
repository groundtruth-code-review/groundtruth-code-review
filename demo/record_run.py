"""Record the review shown in the product video.

Builds a small shop repo in a temp folder, then runs Groundtruth's own pipeline
and GitHub publisher on it twice: once on the pull request, once after the fix.
Only two things are stand-ins: the model's replies (written by hand below) and
GitHub itself (kept in memory). Everything else the video shows is real output.

    python demo/record_run.py    # writes demo/run.js
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from adapters.github import publish  # noqa: E402
from groundtruth_review import cli  # noqa: E402
from groundtruth_review.config import Config  # noqa: E402
from groundtruth_review.context_engine import engine  # noqa: E402
from groundtruth_review.llm.client import LlmClient  # noqa: E402

MODEL = "anthropic/claude-opus-5-6"

BASE = {
    "shop/customers.py": '''from shop.db import customers


def find_customer(order):
    return customers.get(order.customer_id)
''',
    "shop/orders.py": '''from shop.db import orders


def create_order(cart, customer_id):
    return orders.insert(cart=cart, customer_id=customer_id)
''',
    "shop/checkout.py": '''from shop.orders import create_order
from shop.payments import charge
from shop.receipts import send_receipt


def checkout(cart, card, customer_id):
    order = create_order(cart, customer_id)
    charge(card, order.total)
    send_receipt(order)
    return order
''',
    "shop/receipts.py": '''from shop.customers import find_customer
from shop.mail import send


def send_receipt(order):
    customer = find_customer(order)
    send(customer.email, "Your receipt", order.total)
''',
    "jobs/reorder.py": '''from shop.orders import create_order


def run(subscriptions):
    for sub in subscriptions:
        create_order(sub.cart, sub.customer_id)
''',
}

CHANGE = {
    "shop/customers.py": '''from shop.db import customers


def find_customer(order):
    if order.customer_id is None:
        return None  # guest checkout
    return customers.get(order.customer_id)
''',
    "shop/orders.py": '''from shop.db import orders


def create_order(cart, customer_id, email):
    return orders.insert(cart=cart, customer_id=customer_id, email=email)
''',
    "shop/checkout.py": '''from shop.forms import validate_email
from shop.orders import create_order
from shop.payments import charge
from shop.receipts import send_receipt


def checkout(cart, card, email, customer_id=None):
    validate_email(email)
    order = create_order(cart, customer_id, email)
    charge(card, order.total)
    send_receipt(order)
    return order
''',
}

FIX = {
    "shop/receipts.py": '''from shop.mail import send


def send_receipt(order):
    send(order.email, "Your receipt", order.total)
''',
    "jobs/reorder.py": '''from shop.orders import create_order


def run(subscriptions):
    for sub in subscriptions:
        create_order(sub.cart, sub.customer_id, sub.email)
''',
}

CRASH = "Guest orders crash after payment, when the receipt is sent"
EMAIL = "Guest email is used without validation"
SESSION = "Guest email is stored in the session in plain text"

FINDINGS = [
    {
        "file": "shop/customers.py", "line": 6, "category": "correctness", "severity": "high",
        "confidence": 0.96, "title": CRASH,
        "explanation": "find_customer() now returns None for guests, but send_receipt() reads "
        "customer.email. The card is already charged by then.",
        "quoted_code": "        return None  # guest checkout", "suggested_fix": None,
    },
    {
        "file": "shop/checkout.py", "line": 9, "category": "security", "severity": "medium",
        "confidence": 0.8, "title": EMAIL,
        "explanation": "The address goes straight into the order.",
        "quoted_code": "    order = create_order(cart, customer_id, email)", "suggested_fix": None,
    },
    {
        "file": "shop/checkout.py", "line": 8, "category": "security", "severity": "high",
        "confidence": 0.85, "title": SESSION,
        "explanation": "Session data is readable by the browser.",
        "quoted_code": '    session["guest_email"] = email', "suggested_fix": None,
    },
]
VERDICTS = {
    CRASH: (True, 0.96, "send_receipt() reads customer.email with no check for None."),
    EMAIL: (False, 0.95, "checkout() calls validate_email(email) one line earlier."),
}
SUMMARY = (
    "Guest checkout breaks two places this pull request does not touch: "
    "sending receipts and the subscription reorder job."
)


class MockModel(LlmClient):
    """The real client, with its network call replaced by the replies above."""

    fixed = False

    def complete_json(self, system: str, user: str, *args, **kwargs) -> dict:
        if "writing the summary comment" in system:
            return {"summary": SUMMARY}
        if "skeptical staff engineer" in system:
            real, confidence, reason = next(v for title, v in VERDICTS.items() if title in user)
            return {"is_real": real, "is_actionable": real, "confidence": confidence, "reason": reason}
        diff = user.split("</diff>")[0]
        return {"findings": [f for f in FINDINGS if not self.fixed and f"+++ b/{f['file']}" in diff]}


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
                      "verdicts": {title: reason for title, (_, _, reason) in VERDICTS.items()}}
    blocks: list = []

    real_build = engine.build_context

    def spy(*args, **kwargs):
        context = real_build(*args, **kwargs)
        blocks[:] = [b.label for b in context.blocks]
        return context

    cli.build_context = spy

    def review(workspace, base, head, _model, seen, **_):
        outcome = cli.run_review(
            Path(workspace), base, head, config=config,
            llm=MockModel(model=MODEL), seen_fingerprints=set(seen),
        )
        return json.loads(cli.render_json(outcome))

    publish.run_groundtruth_review = review
    publish.GitHubClient = lambda **_: github

    with tempfile.TemporaryDirectory() as folder:
        repo = Path(folder) / "shop"
        repo.mkdir()
        git(repo, "init", "-q")
        base = commit(repo, BASE, "Shop")
        event = Path(folder) / "event.json"
        os.environ.update(
            GITHUB_EVENT_PATH=str(event), GH_TOKEN="none",
            GITHUB_REPOSITORY="demo/shop", GITHUB_WORKSPACE=str(repo)
        )
        for files, message in ((CHANGE, "Add guest checkout"), (FIX, "Use the order's email")):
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
    (HERE / "run.js").write_text("window.RUN = " + json.dumps(recorded, indent=2) + ";\n")


last_outcome: dict = {}


def _keep(outcome: dict, **_) -> None:
    last_outcome.clear()
    last_outcome.update({k: outcome[k] for k in ("findings", "dropped", "model")})


publish.maybe_ingest = _keep

if __name__ == "__main__":
    main()

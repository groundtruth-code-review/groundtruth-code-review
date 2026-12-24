window.RUN = {
  "files": {
    "base": {
      "shop/customers.py": "from shop.db import customers\n\n\ndef find_customer(order):\n    return customers.get(order.customer_id)\n",
      "shop/orders.py": "from shop.db import orders\n\n\ndef create_order(cart, customer_id):\n    return orders.insert(cart=cart, customer_id=customer_id)\n",
      "shop/checkout.py": "from shop.orders import create_order\nfrom shop.payments import charge\nfrom shop.receipts import send_receipt\n\n\ndef checkout(cart, card, customer_id):\n    order = create_order(cart, customer_id)\n    charge(card, order.total)\n    send_receipt(order)\n    return order\n",
      "shop/receipts.py": "from shop.customers import find_customer\nfrom shop.mail import send\n\n\ndef send_receipt(order):\n    customer = find_customer(order)\n    send(customer.email, \"Your receipt\", order.total)\n",
      "jobs/reorder.py": "from shop.orders import create_order\n\n\ndef run(subscriptions):\n    for sub in subscriptions:\n        create_order(sub.cart, sub.customer_id)\n"
    },
    "change": {
      "shop/customers.py": "from shop.db import customers\n\n\ndef find_customer(order):\n    if order.customer_id is None:\n        return None  # guest checkout\n    return customers.get(order.customer_id)\n",
      "shop/orders.py": "from shop.db import orders\n\n\ndef create_order(cart, customer_id, email):\n    return orders.insert(cart=cart, customer_id=customer_id, email=email)\n",
      "shop/checkout.py": "from shop.forms import validate_email\nfrom shop.orders import create_order\nfrom shop.payments import charge\nfrom shop.receipts import send_receipt\n\n\ndef checkout(cart, card, email, customer_id=None):\n    validate_email(email)\n    order = create_order(cart, customer_id, email)\n    charge(card, order.total)\n    send_receipt(order)\n    return order\n"
    },
    "fix": {
      "shop/receipts.py": "from shop.mail import send\n\n\ndef send_receipt(order):\n    send(order.email, \"Your receipt\", order.total)\n",
      "jobs/reorder.py": "from shop.orders import create_order\n\n\ndef run(subscriptions):\n    for sub in subscriptions:\n        create_order(sub.cart, sub.customer_id, sub.email)\n"
    }
  },
  "runs": [
    {
      "commit": "Add guest checkout",
      "diff": "diff --git a/shop/checkout.py b/shop/checkout.py\nindex 7da722b..b209ae5 100644\n--- a/shop/checkout.py\n+++ b/shop/checkout.py\n@@ -1,10 +1,12 @@\n+from shop.forms import validate_email\n from shop.orders import create_order\n from shop.payments import charge\n from shop.receipts import send_receipt\n \n \n-def checkout(cart, card, customer_id):\n-    order = create_order(cart, customer_id)\n+def checkout(cart, card, email, customer_id=None):\n+    validate_email(email)\n+    order = create_order(cart, customer_id, email)\n     charge(card, order.total)\n     send_receipt(order)\n     return order\ndiff --git a/shop/customers.py b/shop/customers.py\nindex 475c916..65e8609 100644\n--- a/shop/customers.py\n+++ b/shop/customers.py\n@@ -2,4 +2,6 @@ from shop.db import customers\n \n \n def find_customer(order):\n+    if order.customer_id is None:\n+        return None  # guest checkout\n     return customers.get(order.customer_id)\ndiff --git a/shop/orders.py b/shop/orders.py\nindex 6142c7f..a08d6de 100644\n--- a/shop/orders.py\n+++ b/shop/orders.py\n@@ -1,5 +1,5 @@\n from shop.db import orders\n \n \n-def create_order(cart, customer_id):\n-    return orders.insert(cart=cart, customer_id=customer_id)\n+def create_order(cart, customer_id, email):\n+    return orders.insert(cart=cart, customer_id=customer_id, email=email)",
      "context": [
        "shop/checkout.py#L7-12 (changed: signature changed)",
        "shop/customers.py#L4-7 (changed)",
        "shop/orders.py#L4-5 (changed: signature changed)",
        "jobs/reorder.py#L4-6 (caller of create_order, signature changed)",
        "shop/receipts.py#L5-7 (caller of find_customer)"
      ],
      "summary": "<!-- groundtruth-review:summary -->\n## Groundtruth review\n\nGuest checkout breaks two places this pull request does not touch: sending receipts and the subscription reorder job.\n\n**2 verified findings**, grouped by file.\n\n#### `shop/orders.py`\n\n| Severity | Line | Finding | Confidence |\n| --- | --- | --- | --- |\n| **HIGH** | 4 | create_order changed its signature, but jobs/reorder.py:6 still calls it as `create_order(sub.cart, sub.customer_id)`, which does not pass required argument 'email' <br><sub>correctness</sub> | 0.95 |\n\n#### `shop/customers.py`\n\n| Severity | Line | Finding | Confidence |\n| --- | --- | --- | --- |\n| **HIGH** | 6 | Guest orders crash after payment, when the receipt is sent <br><sub>correctness</sub> | 0.92 |\n\nEvery row also has its own inline comment on the line it names.\n\n<sub>2 candidate finding(s) did not survive verification. Reviewed with `anthropic/claude-opus-5-6` \u00b7 estimated $0.0776.</sub>\n\n<!-- groundtruth-review:fingerprints a415ce88917dda7c344dec292dd36c3084fc469f c6786dd80a4258e2eac4286e7a43e0b2ec6f86e5 -->\n<!-- groundtruth-review:last-sha f345859947d5e2550bfe257a689932cfc0b46873 -->",
      "comments": [
        "**HIGH** \u00b7 correctness \u00b7 confidence 0.95\n\ncreate_order changed its signature, but jobs/reorder.py:6 still calls it as `create_order(sub.cart, sub.customer_id)`, which does not pass required argument 'email'\n\n```\ndef create_order(cart, customer_id, email):\n```\n\n_Checked by parsing, not by a model: jobs/reorder.py:6 `create_order(sub.cart, sub.customer_id)` does not pass required argument 'email'_\n\n<!-- groundtruth-review:finding a415ce88917dda7c344dec292dd36c3084fc469f -->",
        "**HIGH** \u00b7 correctness \u00b7 confidence 0.92\n\nGuest orders crash after payment, when the receipt is sent\n\nfind_customer() now returns None for guests, but send_receipt() reads customer.email. The card is already charged by then.\n\n```\n        return None  # guest checkout\n```\n\n<!-- groundtruth-review:finding c6786dd80a4258e2eac4286e7a43e0b2ec6f86e5 -->"
      ],
      "comment_lines": [
        "shop/orders.py:4",
        "shop/customers.py:6"
      ],
      "resolved_threads": 0,
      "outcome": {
        "findings": [
          {
            "file": "shop/orders.py",
            "line": 4,
            "category": "correctness",
            "severity": "high",
            "title": "create_order changed its signature, but jobs/reorder.py:6 still calls it as `create_order(sub.cart, sub.customer_id)`, which does not pass required argument 'email'",
            "quoted_code": "def create_order(cart, customer_id, email):",
            "confidence": 0.95,
            "fingerprint": "a415ce88917dda7c344dec292dd36c3084fc469f",
            "proof": "Checked by parsing, not by a model: jobs/reorder.py:6 `create_order(sub.cart, sub.customer_id)` does not pass required argument 'email'"
          },
          {
            "file": "shop/customers.py",
            "line": 6,
            "category": "correctness",
            "severity": "high",
            "title": "Guest orders crash after payment, when the receipt is sent",
            "quoted_code": "        return None  # guest checkout",
            "confidence": 0.9216,
            "fingerprint": "c6786dd80a4258e2eac4286e7a43e0b2ec6f86e5",
            "explanation": "find_customer() now returns None for guests, but send_receipt() reads customer.email. The card is already charged by then."
          }
        ],
        "dropped": [
          {
            "file": "shop/checkout.py",
            "line": 8,
            "category": "security",
            "severity": "high",
            "title": "Guest email is stored in the session in plain text",
            "quoted_code": "    session[\"guest_email\"] = email",
            "confidence": null,
            "fingerprint": "fb9e8c1e10952cb7368d5df8d364e441cb0053ef",
            "explanation": "Session data is readable by the browser.",
            "dropped_at": "hallucination",
            "reason": "quoted_code was not found in the diff or assembled context"
          },
          {
            "file": "shop/checkout.py",
            "line": 9,
            "category": "security",
            "severity": "medium",
            "title": "Guest email is used without validation",
            "quoted_code": "    order = create_order(cart, customer_id, email)",
            "confidence": 0.0,
            "fingerprint": "17d4e67217e1ea5f3e6ed6577ca6d0203c3c6ff1",
            "explanation": "The address goes straight into the order.",
            "dropped_at": "low_confidence",
            "reason": "checkout() calls validate_email(email) one line earlier."
          }
        ],
        "model": "anthropic/claude-opus-5-6"
      }
    },
    {
      "commit": "Use the order's email",
      "diff": "diff --git a/jobs/reorder.py b/jobs/reorder.py\nindex 790068d..e6d8234 100644\n--- a/jobs/reorder.py\n+++ b/jobs/reorder.py\n@@ -3,4 +3,4 @@ from shop.orders import create_order\n \n def run(subscriptions):\n     for sub in subscriptions:\n-        create_order(sub.cart, sub.customer_id)\n+        create_order(sub.cart, sub.customer_id, sub.email)\ndiff --git a/shop/checkout.py b/shop/checkout.py\nindex 7da722b..b209ae5 100644\n--- a/shop/checkout.py\n+++ b/shop/checkout.py\n@@ -1,10 +1,12 @@\n+from shop.forms import validate_email\n from shop.orders import create_order\n from shop.payments import charge\n from shop.receipts import send_receipt\n \n \n-def checkout(cart, card, customer_id):\n-    order = create_order(cart, customer_id)\n+def checkout(cart, card, email, customer_id=None):\n+    validate_email(email)\n+    order = create_order(cart, customer_id, email)\n     charge(card, order.total)\n     send_receipt(order)\n     return order\ndiff --git a/shop/customers.py b/shop/customers.py\nindex 475c916..65e8609 100644\n--- a/shop/customers.py\n+++ b/shop/customers.py\n@@ -2,4 +2,6 @@ from shop.db import customers\n \n \n def find_customer(order):\n+    if order.customer_id is None:\n+        return None  # guest checkout\n     return customers.get(order.customer_id)\ndiff --git a/shop/orders.py b/shop/orders.py\nindex 6142c7f..a08d6de 100644\n--- a/shop/orders.py\n+++ b/shop/orders.py\n@@ -1,5 +1,5 @@\n from shop.db import orders\n \n \n-def create_order(cart, customer_id):\n-    return orders.insert(cart=cart, customer_id=customer_id)\n+def create_order(cart, customer_id, email):\n+    return orders.insert(cart=cart, customer_id=customer_id, email=email)\ndiff --git a/shop/receipts.py b/shop/receipts.py\nindex dc6b8fd..6b26de0 100644\n--- a/shop/receipts.py\n+++ b/shop/receipts.py\n@@ -1,7 +1,5 @@\n-from shop.customers import find_customer\n from shop.mail import send\n \n \n def send_receipt(order):\n-    customer = find_customer(order)\n-    send(customer.email, \"Your receipt\", order.total)\n+    send(order.email, \"Your receipt\", order.total)",
      "context": [
        "jobs/reorder.py#L4-6 (changed)",
        "shop/checkout.py#L7-12 (changed: signature changed)",
        "shop/customers.py#L4-7 (changed)",
        "shop/orders.py#L4-5 (changed: signature changed)",
        "shop/receipts.py#L4-5 (changed)"
      ],
      "summary": "<!-- groundtruth-review:summary -->\n## Groundtruth review\n\nNo findings survived the quality gate.\n<sub>Reviewed with `anthropic/claude-opus-5-6` \u00b7 estimated $0.0927.</sub>\n\n<!-- groundtruth-review:fingerprints a415ce88917dda7c344dec292dd36c3084fc469f c6786dd80a4258e2eac4286e7a43e0b2ec6f86e5 -->\n<!-- groundtruth-review:last-sha f3de59e3be987a865412808a6d85b1e0cb3fe852 -->",
      "comments": [],
      "comment_lines": [],
      "resolved_threads": 2,
      "outcome": {
        "findings": [],
        "dropped": [],
        "model": "anthropic/claude-opus-5-6"
      }
    }
  ],
  "verdicts": {
    "Guest orders crash after payment, when the receipt is sent": "send_receipt() reads customer.email with no check for None.",
    "Guest email is used without validation": "checkout() calls validate_email(email) one line earlier."
  }
};

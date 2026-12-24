from __future__ import annotations

import re
from typing import Any

from app.config import AppConfig
from app.db import FinanceDatabase
from app.rules import Rule, RulesEngine, append_rule_to_yaml


def categorize_transaction_and_compile_rule(
    db: FinanceDatabase,
    config: AppConfig,
    tx_id: int,
    *,
    category: str,
    create_rule: bool = True,
    merchant_clean_override: str | None = None,
    rule_pattern_override: str | None = None,
) -> dict[str, Any]:
    """Confirm a transaction's category, optionally compile a deterministic rule, and re-apply."""
    chosen = (category or "").strip()
    if not chosen:
        raise ValueError("Category is required.")

    with db.connect() as conn:
        cats = db.list_categories(conn)
        cat_map = {str(c["name"]).lower(): (int(c["id"]), str(c["name"])) for c in cats}
        if chosen.lower() not in cat_map:
            raise ValueError(f"Unknown category '{chosen}'.")
        cat_id, canonical_cat = cat_map[chosen.lower()]

        tx = conn.execute(
            "SELECT id, merchant_raw, merchant_clean, suggested_rule_pattern FROM transactions WHERE id = ?;",
            (tx_id,),
        ).fetchone()
        if tx is None:
            raise KeyError(f"Transaction {tx_id} not found.")

        is_transfer = 1 if canonical_cat.lower() == "transfers & cc payments" else 0
        clean_name = (merchant_clean_override or "").strip()
        clean_name = clean_name or str(tx["merchant_clean"] or tx["merchant_raw"]).strip()
        suggested_pat = str(tx["suggested_rule_pattern"] or "").strip()

        conn.execute(
            """
            UPDATE transactions
            SET category_id = ?,
                merchant_clean = ?,
                categorized_by = 'user',
                confidence = 1.0,
                needs_review = 0,
                review_reason = NULL,
                is_transfer = CASE WHEN ? = 1 THEN 1 ELSE is_transfer END,
                updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
            WHERE id = ?;
            """,
            (cat_id, clean_name, is_transfer, tx_id),
        )

    rule_name: str | None = None
    auto_applied = 0
    if create_rule and clean_name:
        explicit_rename = bool(
            (merchant_clean_override or "").strip()
            and (merchant_clean_override or "").strip().lower()
            != str(tx["merchant_clean"] or "").strip().lower()
        )
        if (rule_pattern_override or "").strip():
            rule_pattern = str(rule_pattern_override).strip()
        elif (
            not explicit_rename
            and len(suggested_pat) >= 3
            and (
                suggested_pat.lower() in str(tx["merchant_raw"] or "").lower()
                or suggested_pat.lower() in clean_name.lower()
            )
        ):
            rule_pattern = suggested_pat
        else:
            rule_pattern = clean_name
        slug = re.sub(r"[^a-z0-9]+", "_", clean_name.lower()).strip("_")[:36] or f"tx_{tx_id}"
        rule = Rule(
            name=f"user_{slug}",
            priority=15,
            field="merchant",
            pattern=rule_pattern,
            match_type="contains",
            category=canonical_cat,
            merchant_clean_override=clean_name,
            is_transfer=bool(is_transfer),
            source="user_review",
            enabled=True,
        )
        append_rule_to_yaml(config.rules_path, rule)
        rule_name = rule.name
        stats = RulesEngine.from_yaml(config.rules_path).apply_to_database(db, only_uncategorized=True)
        auto_applied = int(stats.get("matched", 0))

    return {
        "ok": True,
        "tx_id": tx_id,
        "category": canonical_cat,
        "rule_compiled": rule_name,
        "auto_categorized_count": auto_applied,
    }

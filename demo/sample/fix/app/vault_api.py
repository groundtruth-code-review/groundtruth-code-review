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
    source: str,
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
                is_transfer = CASE WHEN ? = 1 OR transfer_pair_id IS NOT NULL THEN 1 ELSE 0 END,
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
            source=source,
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
        "is_transfer": is_transfer,
        "rule_compiled": rule_name,
        "auto_categorized_count": auto_applied,
    }


REVIEW_MODEL_REASONS = ("low_llm_confidence", "strict_review", "claude_suggestion")


def confirm_review_items(
    db: FinanceDatabase,
    config: AppConfig,
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Confirm categories from the review screen.

    For a category confirmation (`create_rule` true) every other held-back transaction at the
    same merchant is confirmed too, and one rule is compiled so the merchant is filed
    automatically next time. With `create_rule` false only that transaction is marked
    reviewed (used for statement-reconciliation checks).
    """
    confirmed = 0
    rules: list[str] = []
    seen_merchants: set[str] = set()
    for item in items:
        tx_id = int(item["id"])
        category = str(item.get("category") or "").strip()
        create_rule = bool(item.get("create_rule", True))
        with db.connect_readonly() as conn:
            row = conn.execute(
                "SELECT merchant_raw, merchant_clean FROM transactions WHERE id = ?;", (tx_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"Transaction {tx_id} not found.")
        merchant_key = str(row["merchant_clean"] or row["merchant_raw"]).strip().lower()
        if create_rule and merchant_key in seen_merchants:
            continue
        result = categorize_transaction_and_compile_rule(
            db, config, tx_id, category=category,
            source="user_review", create_rule=create_rule,
        )
        confirmed += 1
        if result.get("rule_compiled"):
            rules.append(str(result["rule_compiled"]))
        if create_rule:
            seen_merchants.add(merchant_key)
            with db.connect() as conn:
                cat_id = conn.execute(
                    "SELECT id FROM categories WHERE LOWER(name) = LOWER(?);", (result["category"],)
                ).fetchone()[0]
                placeholders = ",".join("?" for _ in REVIEW_MODEL_REASONS)
                cur = conn.execute(
                    f"""
                    UPDATE transactions
                    SET category_id = ?, categorized_by = 'user', confidence = 1.0,
                        needs_review = 0, review_reason = NULL,
                        is_transfer = CASE WHEN ? = 1 OR transfer_pair_id IS NOT NULL THEN 1 ELSE 0 END,
                        updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                    WHERE id != ?
                      AND LOWER(TRIM(COALESCE(merchant_clean, merchant_raw))) = ?
                      AND (categorized_by = 'uncategorized'
                           OR (needs_review = 1 AND review_reason IN ({placeholders})));
                    """,
                    (cat_id, result["is_transfer"], tx_id, merchant_key, *REVIEW_MODEL_REASONS),
                )
                confirmed += int(cur.rowcount or 0)
    return {"ok": True, "confirmed": confirmed, "rules_compiled": rules}

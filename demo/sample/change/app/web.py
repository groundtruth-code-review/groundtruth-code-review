from app.vault_api import categorize_transaction_and_compile_rule, confirm_review_items


def api_categorize_tx(db, cfg, tx_id, req):
    return categorize_transaction_and_compile_rule(
        db, cfg, tx_id, category=req["category"], source="user_edit"
    )


def api_review_confirm(db, cfg, items):
    return confirm_review_items(db, cfg, items)

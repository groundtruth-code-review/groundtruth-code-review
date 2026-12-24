from app.vault_api import categorize_transaction_and_compile_rule


def api_categorize_tx(db, cfg, tx_id, req):
    return categorize_transaction_and_compile_rule(db, cfg, tx_id, category=req["category"])

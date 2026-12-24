from app.vault_api import categorize_transaction_and_compile_rule


def run_action(kind, p, db, config):
    if kind == "categorize":
        return categorize_transaction_and_compile_rule(
            db, config, int(p["tx_id"]), category=p["category"],
            create_rule=bool(p["create_rule"]), source="assistant",
        )
    raise ValueError(f"Unknown action kind {kind!r}.")

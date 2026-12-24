"""Stand-in for the app's rule engine. The bugs in the demo do not depend on it."""

from dataclasses import dataclass


@dataclass
class Rule:
    name: str
    priority: int
    field: str
    pattern: str
    match_type: str
    category: str
    merchant_clean_override: str
    is_transfer: bool
    source: str
    enabled: bool


def append_rule_to_yaml(rules_path, rule):
    pass


class RulesEngine:
    @classmethod
    def from_yaml(cls, path):
        return cls()

    def apply_to_database(self, db, only_uncategorized=True):
        return {"matched": 0}

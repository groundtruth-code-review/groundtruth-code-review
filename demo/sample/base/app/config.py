from dataclasses import dataclass


@dataclass
class AppConfig:
    rules_path: str = "rules.yaml"

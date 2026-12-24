from dataclasses import dataclass


@dataclass
class AppConfig:
    rules_path: str = "rules.yaml"
    bank_api_key: str = "demo-4f9a81c2d7e6"

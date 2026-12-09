import yaml
import os
from typing import Dict, Any

DEFAULT_PUBLIC_PATHS = [
    "/health",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/dashboard",
    "/framework-docs",
]

DEFAULTS: Dict[str, Any] = {
    "plugins": {"autoload": True},
    "runtime": {"max_turns": 5},
    "auth": {
        "enabled": False,
        "provider": "oidc",
        "public_paths": list(DEFAULT_PUBLIC_PATHS),
    },
}


class ConfigLoader:
    def __init__(self, config_path: str = "antilogix.yaml"):
        self._settings: Dict[str, Any] = {}
        self.config_path = config_path

    def load(self) -> Dict[str, Any]:
        """
        Reads the YAML file, merges safe defaults, and returns settings.
        """
        settings = dict(DEFAULTS)

        if not os.path.exists(self.config_path):
            print(f"Warning: {self.config_path} not found. Using defaults.")
            self._settings = settings
            return self._settings

        with open(self.config_path, "r") as file:
            loaded = yaml.safe_load(file) or {}

        settings.update(loaded)
        for key, default_value in DEFAULTS.items():
            if isinstance(default_value, dict):
                settings[key] = {**default_value, **settings.get(key, {})}

        self._settings = settings
        return self._settings

    def get(self, key: str, default: Any = None) -> Any:
        return self._settings.get(key, default)

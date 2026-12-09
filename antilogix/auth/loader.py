import importlib
from typing import Any, Dict, Optional

from antilogix.core.interfaces.auth import AuthProvider
from antilogix.core.registry import PluginRegistry


def build_auth(settings: Dict[str, Any]) -> Optional[AuthProvider]:
    """Load the configured auth provider.

    Auth stays off unless ``auth.enabled`` is true, so existing apps keep
    their current behavior. ``auth.provider`` selects a built-in name
    (``oidc``, ``oauth``, ``keycloak``, ``okta``, ``api_key``) or a name
    registered by ``auth.module``.
    """
    auth_config = settings.get("auth") or {}
    if not auth_config.get("enabled", False):
        print("Auth is disabled.")
        return None

    registry = PluginRegistry()
    registry.autoload()

    module_path = auth_config.get("module")
    if module_path:
        module = importlib.import_module(module_path)
        if hasattr(module, "register"):
            module.register(registry)

    provider_name = auth_config.get("provider") or "oidc"
    provider = registry.get_auth(provider_name, config=auth_config)
    print(f"Auth enabled. Provider: {provider_name}")
    return provider

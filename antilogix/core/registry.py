import importlib
import pkgutil
from typing import Any, Dict, Type, Union

from .interfaces.agent import Agent
from .interfaces.auth import AuthProvider
from .interfaces.llm import LLM
from .interfaces.memory import Memory

PluginFactory = Union[Type[Agent], Type[LLM], Type[Memory], Type[AuthProvider], Any]

AUTOLOAD_PACKAGES = (
    "antilogix.plugins.llms",
    "antilogix.plugins.agents",
    "antilogix.plugins.memory",
    "antilogix.plugins.auth",
)


class PluginRegistry:
    """Registers plugins by category + name; supports convention-based autoload."""

    def __init__(self) -> None:
        self._llms: Dict[str, PluginFactory] = {}
        self._agents: Dict[str, PluginFactory] = {}
        self._memory: Dict[str, PluginFactory] = {}
        self._auth: Dict[str, PluginFactory] = {}

    def register_llm(self, name: str, plugin: PluginFactory) -> None:
        self._llms[name] = plugin

    def register_agent(self, name: str, plugin: PluginFactory) -> None:
        self._agents[name] = plugin

    def register_memory(self, name: str, plugin: PluginFactory) -> None:
        self._memory[name] = plugin

    def register_auth(self, name: str, plugin: PluginFactory) -> None:
        self._auth[name] = plugin

    def get_llm(self, name: str) -> LLM:
        if name not in self._llms:
            raise KeyError(f"LLM plugin '{name}' not found. Available: {list(self._llms)}")
        return self._resolve(self._llms[name])

    def get_auth(self, name: str, config: Dict[str, Any] | None = None) -> AuthProvider:
        if name not in self._auth:
            raise KeyError(f"Auth plugin '{name}' not found. Available: {list(self._auth)}")
        return self._resolve(self._auth[name], config=config or {})

    def get_agent(self, name: str, llm: LLM) -> Agent:
        if name not in self._agents:
            raise KeyError(f"Agent plugin '{name}' not found. Available: {list(self._agents)}")
        return self._resolve(self._agents[name], llm=llm)

    def autoload(self) -> None:
        """Scan plugin packages, import modules, call register(registry) when present."""
        for package_name in AUTOLOAD_PACKAGES:
            package = importlib.import_module(package_name)
            if not hasattr(package, "__path__"):
                continue
            for module_info in pkgutil.iter_modules(package.__path__):
                module = importlib.import_module(f"{package_name}.{module_info.name}")
                if hasattr(module, "register"):
                    module.register(self)

    def _resolve(self, plugin: PluginFactory, **kwargs: Any) -> Any:
        if isinstance(plugin, type):
            return plugin(**kwargs) if kwargs else plugin()
        return plugin

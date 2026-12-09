from typing import Callable, List


class LifecycleManager:
    """Minimal lifecycle hooks for startup and shutdown boundaries."""

    _instance = None

    def __init__(self) -> None:
        self._start_hooks: List[Callable[[], None]] = []
        self._shutdown_hooks: List[Callable[[], None]] = []

    @classmethod
    def get_instance(cls) -> "LifecycleManager":
        if cls._instance is None:
            cls._instance = LifecycleManager()
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Reset singleton — useful in tests."""
        cls._instance = None

    def on_start(self, hook: Callable[[], None]) -> None:
        self._start_hooks.append(hook)

    def on_shutdown(self, hook: Callable[[], None]) -> None:
        self._shutdown_hooks.append(hook)

    def start(self) -> None:
        for hook in self._start_hooks:
            hook()

    def shutdown(self) -> None:
        for hook in self._shutdown_hooks:
            hook()

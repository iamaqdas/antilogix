from antilogix.config import ConfigLoader
from antilogix.core.lifecycle import LifecycleManager
from antilogix.core.registry import PluginRegistry
from antilogix.runtime.agent_runner import AgentRunner
from antilogix.runtime.context import RuntimeContext


def run_v1_agent(
    agent_name: str,
    llm_name: str,
    config_path: str = "antilogix.yaml",
    prompt: str = "Hello",
) -> RuntimeContext:
    """
    v1 CLI execution path: load config, autoload plugins, run AgentRunner loop.
    """
    settings = ConfigLoader(config_path).load()
    max_turns = settings.get("runtime", {}).get("max_turns", 5)
    autoload = settings.get("plugins", {}).get("autoload", True)

    registry = PluginRegistry()
    if autoload:
        registry.autoload()

    lifecycle = LifecycleManager.get_instance()
    lifecycle.start()

    try:
        llm = registry.get_llm(llm_name)
        agent = registry.get_agent(agent_name, llm=llm)
        context = RuntimeContext(max_turns=max_turns)
        context.messages.append({"role": "user", "content": prompt})

        runner = AgentRunner(agent, context)
        return runner.run()
    finally:
        lifecycle.shutdown()

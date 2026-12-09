import json
from typing import Any, Dict, List, Optional, Tuple


def coalesce(*values: Any) -> Any:
    """Return the first value that is not None (safe for 0, 0.0, and False)."""
    for value in values:
        if value is not None:
            return value
    return None


def parse_tool_arguments(raw_args: Any) -> Dict[str, Any]:
    """Parse tool arguments from a JSON string or dict into a plain dict."""
    if raw_args is None:
        return {}
    if isinstance(raw_args, dict):
        return raw_args
    if isinstance(raw_args, str):
        stripped = raw_args.strip()
        if not stripped:
            return {}
        try:
            parsed = json.loads(stripped)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except json.JSONDecodeError:
            return {"raw": raw_args}
    return {}


def serialize_tool_call(tc: Any, include_extra: bool = False) -> Dict[str, Any]:
    """Normalize a ToolCall, OpenAI SDK tool call object, or dict into a plain dict."""
    if isinstance(tc, dict):
        fn = tc.get("function") or {}
        name = fn.get("name") or tc.get("name") or ""
        raw_args = fn.get("arguments") if "arguments" in fn else tc.get("arguments", {})
        args_str = raw_args if isinstance(raw_args, str) else json.dumps(raw_args or {})
        result: Dict[str, Any] = {
            "id": tc.get("id") or tc.get("call_id") or "",
            "type": tc.get("type") or "function",
            "function": {
                "name": name,
                "arguments": args_str,
            },
        }
        if include_extra and tc.get("thought_signature"):
            result["thought_signature"] = tc["thought_signature"]
        return result

    if hasattr(tc, "to_dict"):
        return tc.to_dict(include_extra=include_extra)

    # Fallback for OpenAI SDK ChatCompletionMessageToolCall or similar objects
    fn_obj = getattr(tc, "function", None)
    name = getattr(fn_obj, "name", None) or getattr(tc, "name", "") or ""
    raw_args = getattr(fn_obj, "arguments", None)
    if raw_args is None:
        raw_args = getattr(tc, "arguments", {})
    args_str = raw_args if isinstance(raw_args, str) else json.dumps(raw_args or {})

    return {
        "id": getattr(tc, "id", None) or getattr(tc, "call_id", "") or "",
        "type": getattr(tc, "type", "function") or "function",
        "function": {
            "name": name,
            "arguments": args_str,
        },
    }


def normalize_messages(prompt: Any, include_extra: bool = False) -> List[Dict[str, Any]]:
    """Normalize a string prompt or message history list into plain message dicts."""
    if not isinstance(prompt, list):
        return [
            {"role": "system", "content": "You are a helpful agent."},
            {"role": "user", "content": str(prompt)},
        ]

    normalized: List[Dict[str, Any]] = []
    for msg in prompt:
        if not isinstance(msg, dict):
            normalized.append({"role": "user", "content": str(msg)})
            continue

        entry: Dict[str, Any] = {"role": msg.get("role", "user")}
        if "content" in msg:
            entry["content"] = msg["content"]
        if msg.get("tool_calls"):
            entry["tool_calls"] = [
                serialize_tool_call(tc, include_extra=include_extra)
                for tc in msg["tool_calls"]
            ]
        if "tool_call_id" in msg:
            entry["tool_call_id"] = msg["tool_call_id"]
        if "name" in msg:
            entry["name"] = msg["name"]
        normalized.append(entry)

    return normalized


def extract_system_and_messages(
    messages: List[Dict[str, Any]],
) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    """Split system/developer prompts from conversational messages."""
    system_parts: List[str] = []
    remaining: List[Dict[str, Any]] = []

    for msg in messages:
        role = msg.get("role")
        if role in ("system", "developer"):
            content = msg.get("content")
            if content:
                system_parts.append(str(content))
        else:
            remaining.append(msg)

    system_text = "\n\n".join(system_parts) if system_parts else None
    return system_text, remaining


def extract_tool_spec(tool: Dict[str, Any]) -> Tuple[str, str, Dict[str, Any]]:
    """Extract (name, description, parameters) from an OpenAI or flat tool schema."""
    if "function" in tool and isinstance(tool["function"], dict):
        fn = tool["function"]
    else:
        fn = tool

    name = fn.get("name", "")
    description = fn.get("description", "")
    parameters = fn.get("parameters") or fn.get("input_schema") or {
        "type": "object",
        "properties": {},
    }
    return name, description, parameters

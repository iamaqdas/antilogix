import inspect
import types
from enum import Enum
from typing import Any, Callable, Dict, Literal, Union, get_args, get_origin


def _annotation_to_schema(annotation: Any) -> Dict[str, Any]:
    """Convert a Python type annotation into a JSON Schema property dict."""
    if annotation is inspect.Parameter.empty or annotation is Any:
        return {"type": "string"}

    origin = get_origin(annotation)
    args = get_args(annotation)

    # Unwrap Optional[T] / Union[T, None] / T | None
    if origin is Union or (hasattr(types, "UnionType") and origin is types.UnionType):
        non_none = [arg for arg in args if arg is not type(None)]
        if len(non_none) == 1:
            return _annotation_to_schema(non_none[0])
        return {"type": "string"}

    if origin is Literal:
        values = list(args)
        val_type = "string"
        if values and all(isinstance(v, bool) for v in values):
            val_type = "boolean"
        elif values and all(isinstance(v, int) for v in values):
            val_type = "integer"
        elif values and all(isinstance(v, (int, float)) for v in values):
            val_type = "number"
        return {"type": val_type, "enum": values}

    if origin in (list, tuple, set):
        item_schema = _annotation_to_schema(args[0]) if args else {"type": "string"}
        return {"type": "array", "items": item_schema}

    if origin is dict:
        return {"type": "object"}

    if isinstance(annotation, type) and issubclass(annotation, Enum):
        values = [member.value for member in annotation]
        return {"type": "string", "enum": values}

    if annotation is int:
        return {"type": "integer"}
    if annotation is float:
        return {"type": "number"}
    if annotation is bool:
        return {"type": "boolean"}
    if annotation is dict:
        return {"type": "object"}
    if annotation in (list, tuple, set):
        return {"type": "array", "items": {"type": "string"}}

    return {"type": "string"}


class Tool:
    """
    Wraps a python function into an LLM-compatible tool.
    """

    def __init__(self, func: Callable):
        self.func = func
        self.name = func.__name__
        self.description = (func.__doc__ or "No description provided.").strip()
        self.schema = self._generate_schema()

    def _generate_schema(self) -> Dict[str, Any]:
        """
        Auto-generates OpenAI-compatible function schema from the python function signature.
        """
        sig = inspect.signature(self.func)
        parameters: Dict[str, Any] = {
            "type": "object",
            "properties": {},
            "required": [],
        }

        for name, param in sig.parameters.items():
            prop_schema = _annotation_to_schema(param.annotation)
            prop_schema["description"] = name
            parameters["properties"][name] = prop_schema

            if param.default == inspect.Parameter.empty:
                parameters["required"].append(name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": parameters,
            },
        }

    def execute(self, **kwargs):
        """Runs the actual python code synchronously."""
        return self.func(**kwargs)

    async def aexecute(self, **kwargs):
        """Runs sync or async python tool functions."""
        result = self.func(**kwargs)
        if inspect.isawaitable(result):
            return await result
        return result
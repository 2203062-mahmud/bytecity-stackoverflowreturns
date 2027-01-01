"""Turns our types into the JSON schema that models must follow."""

from typing import Any

from pydantic import BaseModel

type Json = dict[str, Any]


def strict_schema(output_type: type[BaseModel]) -> Json:
    """Strict mode wants every field required, no defaults and no extra fields."""
    return _make_strict(output_type.model_json_schema())


def _make_strict(schema: Json) -> Json:
    strict = {name: value for name, value in schema.items() if name not in ("default", "title")}
    for group in ("properties", "$defs"):
        if group in strict:
            strict[group] = {name: _make_strict(part) for name, part in strict[group].items()}
    if "properties" in strict:
        strict["required"] = list(strict["properties"])
        strict["additionalProperties"] = False
    if "items" in strict:
        strict["items"] = _make_strict(strict["items"])
    if "anyOf" in strict:
        strict["anyOf"] = [_make_strict(choice) for choice in strict["anyOf"]]
    return strict

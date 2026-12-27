"""A small JSON-Schema checker for model output.

The API promises schema-valid output, but model output is data from outside the
program, so it is validated again here. Supports the subset the app uses:
type, enum, required, properties, additionalProperties: false, items.
"""

_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}


def _type_ok(value, expected):
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)

    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    return isinstance(value, _TYPES[expected])


def validate(value, schema, path="$"):
    """Return a list of problems (empty when ``value`` fits ``schema``)."""

    problems = []

    expected = schema.get("type")

    if expected and not _type_ok(value, expected):
        return [f"{path}: expected {expected}, got {type(value).__name__}"]

    if "enum" in schema and value not in schema["enum"]:
        problems.append(f"{path}: {value!r} is not one of {schema['enum']}")

    if expected == "object":
        properties = schema.get("properties", {})

        for key in schema.get("required", []):
            if key not in value:
                problems.append(f"{path}: missing required '{key}'")

        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in properties:
                    problems.append(f"{path}: unexpected property '{key}'")

        for key, sub_schema in properties.items():
            if key in value:
                problems.extend(validate(value[key], sub_schema, f"{path}.{key}"))

    if expected == "array" and "items" in schema:
        for index, item in enumerate(value):
            problems.extend(validate(item, schema["items"], f"{path}[{index}]"))

    return problems

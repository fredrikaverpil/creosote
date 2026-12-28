from typing import TypeGuard


def is_dict_of_objects(value: object) -> TypeGuard[dict[str, object]]:
    """Return whether value is a TOML table or JSON object, typed for key lookups."""
    return isinstance(value, dict)

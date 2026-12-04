"""Optional application defaults; backend APIs do not read configuration."""
from dataclasses import fields, replace
from functools import lru_cache
import json
from pathlib import Path

from .pipelines.suggestion_generation import SuggestionSettings


@lru_cache(maxsize=None)
def _load(path: Path) -> SuggestionSettings:
    defaults = SuggestionSettings()
    if not path.exists():
        return defaults
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or set(data) - {"schema_version", "suggestions", "gui"}:
            raise ValueError("Expected schema_version, suggestions and gui sections only")
        if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
            raise ValueError("schema_version must be 1")
        values = data.get("suggestions", {})
        if not isinstance(values, dict):
            raise ValueError("suggestions must be an object")
        supported = {field.name for field in fields(defaults)} - {"snogit_bm25"}
        if set(values) - supported:
            raise ValueError(f"Unknown shared suggestion keys: {', '.join(sorted(set(values) - supported))}; snogit_bm25 belongs under gui.suggestions")
        gui = data.get("gui", {})
        if not isinstance(gui, dict) or set(gui) - {"suggestions"}:
            raise ValueError("gui must be an object containing only suggestions")
        gui_values = gui.get("suggestions", {})
        if not isinstance(gui_values, dict) or set(gui_values) - {"snogit_bm25"}:
            raise ValueError("gui.suggestions must be an object containing only snogit_bm25")
        values = {**values, **gui_values}
        for name, value in values.items():
            baseline = getattr(defaults, name)
            if isinstance(baseline, tuple):
                if not isinstance(value, list) or any(type(item) is not str for item in value):
                    raise ValueError(f"{name} must be an array of strings")
            elif name in {"ancestor_max_distance", "ancestor_max_relative_distance"} and value is None:
                continue
            elif type(baseline) in (bool, int, str):
                if type(value) is not type(baseline):
                    raise ValueError(f"Invalid type for {name}")
            elif type(value) not in (int, float):
                raise ValueError(f"{name} must be a number")
        converted = {name: tuple(value) if isinstance(value, list) else value for name, value in values.items()}
        settings = replace(defaults, **converted)
        settings.validate()
        return settings
    except (OSError, ValueError, TypeError) as error:
        raise ValueError(f"Invalid defaults file {path}: {error}") from error


def suggestion_defaults() -> SuggestionSettings:
    """Resolve once per working directory; restart to pick up configuration changes."""
    return _load(Path("config/defaults.json").resolve())

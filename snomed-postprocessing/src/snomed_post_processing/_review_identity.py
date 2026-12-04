"""Document review keys preserve export provenance without changing source names."""
import json
from collections.abc import Mapping


def document_key(item):
    get = item.get if isinstance(item, Mapping) else lambda name, default=None: getattr(item, name, default)
    document, export_id = get("document", ""), get("export_id")
    return document if export_id is None else "@export:" + json.dumps([export_id, document], ensure_ascii=False)


def document_label(key):
    if key.startswith("@export:"):
        try:
            export_id, name = json.loads(key[len("@export:"):])
            return f"{name} · Export {export_id}"
        except (ValueError, TypeError):
            pass
    return key


def source_document_filter(keys, decisions):
    """Translate review keys only through verified, explicitly selected decisions."""
    keys = set(keys)
    names = {document_key(item): item["document"] for item in decisions}
    if keys - names.keys():
        raise ValueError("Reviewed document filter does not match the selected decisions.")
    return {names[key] for key in keys}

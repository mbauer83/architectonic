"""JSON Schema projection of the backend's declarative settings.

Defaults supply the keys and the types of their concrete values. The section owners supply
the field types for optional values. Semantic validation stays with the runtime readers.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import get_args, get_type_hints

from src.config import auth_settings, limits_settings, mail_settings, settings
from src.domain.deployment.layout import DEPLOYMENT_SETTINGS

type Schema = dict[str, object]

_SCALAR_TYPES: dict[type[object], str] = {bool: "boolean", int: "integer", float: "number", str: "string"}


def object_schema(properties: Mapping[str, Schema]) -> Schema:
    return {"type": "object", "properties": dict(properties), "additionalProperties": False}


def _value_schema(value: object, annotation: object = str) -> Schema:
    if value is None:
        types = get_args(annotation) or (annotation,)
        allowed = [name for kind, name in _SCALAR_TYPES.items() if kind in types]
        return {"type": [*allowed, "null"]}
    if isinstance(value, dict):
        return object_schema({key: _value_schema(item) for key, item in value.items()})
    if isinstance(value, list):
        return {"type": "array", "items": {"type": "string"}}
    return {"type": _SCALAR_TYPES[type(value)]}


def _fields(defaults: Mapping[str, object], annotations: Mapping[str, object]) -> dict[str, Schema]:
    return {name: _value_schema(value, annotations.get(name, str)) for name, value in defaults.items()}


def _text_map(*, allowed: tuple[str, ...] = ()) -> Schema:
    if allowed:
        return object_schema({name: {"type": "string"} for name in allowed})
    return {"type": "object", "additionalProperties": {"type": "string"}}


def settings_document_schema() -> Schema:
    """The shape accepted by settings.yaml, also embedded in the Helm values schema."""
    sections = {name: object_schema(_fields(defaults, {})) for name, defaults in settings._DEFAULTS.items()}

    repo = {name: value for name, value in settings._DEFAULTS["repo_init"].items() if name != "engagement"}
    scoped_repo = object_schema(_fields(repo, {}))
    sections["repo_init"] = object_schema({**_fields(repo, {}), "engagement": scoped_repo, "enterprise": scoped_repo})

    auth = _fields(auth_settings._DEFAULTS, get_type_hints(auth_settings.AuthSettings))
    auth["oidc_group_mapping"] = _text_map()
    auth["mode"] = {"enum": ["none", "required"]}
    auth["transport"] = {"enum": ["http", "https"]}
    sections["auth"] = object_schema(auth)

    mail = _fields(mail_settings._DEFAULTS, get_type_hints(mail_settings.MailSettings))
    mail["templates"] = _text_map(allowed=mail_settings.TEMPLATE_NAMES)
    sections["mail"] = object_schema(mail)
    sections["limits"] = object_schema(_fields(limits_settings._DEFAULTS, {}))

    sections["modules"] = {
        "type": "object",
        "additionalProperties": object_schema({"enabled": {"type": "boolean"}}),
    }
    deployment: dict[str, Schema] = {name: {"type": "string"} for name in DEPLOYMENT_SETTINGS}
    deployment["archive"] = {"type": "object", "additionalProperties": {"type": ["string", "integer"]}}
    sections["deployment"] = object_schema(deployment)
    return object_schema(sections)

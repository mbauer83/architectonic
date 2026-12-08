"""Canonical spelling of PlantUML aliases used by the repository."""


def normalize_puml_alias(alias: str) -> str:
    """Trim surrounding whitespace and replace hyphens with underscores."""
    return alias.strip().replace("-", "_")

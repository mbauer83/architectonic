"""What a write stores of the view derivations a caller states.

A strategy declares the parameters that describe where it runs (`StrategySpec.unstored_parameters`).
They are left out of the stored derivation, and the caller is told, so a diagram never carries one
machine's circumstances to the next reader. The rule is the strategy's own declaration: this module
names no strategy and no parameter.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.derivation.strategy_registry import DerivationStrategyCatalog


@dataclass(frozen=True)
class StoredDerivations:
    derivations: list[dict[str, object]] | None
    warnings: tuple[str, ...] = ()


def _unstored_parameters(derivation: dict[str, object], catalog: DerivationStrategyCatalog) -> frozenset[str]:
    version = derivation.get("strategy_version")
    spec = catalog.lookup_strategy(
        str(derivation.get("strategy") or ""), int(version) if isinstance(version, (int, float)) else 0
    )
    parameters = derivation.get("parameters")
    if spec is None or not isinstance(parameters, dict):
        return frozenset()
    return spec.unstored_parameters & parameters.keys()


def _as_stored(derivation: dict[str, object], left_out: frozenset[str]) -> dict[str, object]:
    parameters = derivation.get("parameters")
    if not left_out or not isinstance(parameters, dict):
        return derivation
    return {**derivation, "parameters": {key: value for key, value in parameters.items() if key not in left_out}}


def _warning(derivation: dict[str, object], left_out: frozenset[str]) -> str:
    names = ", ".join(f"'{name}'" for name in sorted(left_out))
    return (
        f"view_derivations '{derivation.get('id')}': parameter {names} is not stored — strategy "
        f"'{derivation.get('strategy')}' reads it from where the derivation is refreshed, and a stored "
        "value would only hold on the machine that wrote it."
    )


def derivations_as_stored(
    stated: list[dict[str, object]] | None, catalog: DerivationStrategyCatalog
) -> StoredDerivations:
    """*stated* without the parameters its strategies declare unstored, and a warning for each one left out."""
    if not stated:
        return StoredDerivations(stated)
    left_out = [_unstored_parameters(derivation, catalog) for derivation in stated]
    return StoredDerivations(
        derivations=[_as_stored(derivation, names) for derivation, names in zip(stated, left_out, strict=True)],
        warnings=tuple(
            _warning(derivation, names) for derivation, names in zip(stated, left_out, strict=True) if names
        ),
    )

"""The Cedar adapter of the `Authorizer` port.

It asks the engine one question per decision, in the names `policy_model` defines, over a policy set made
of the shipped defaults, the deployment's own policies, and one template link per current grant.

Two things the engine does are read here and turned around:

* **A policy whose evaluation fails is skipped by Cedar — a `forbid` included — and reported only in the
  diagnostics.** A skipped `forbid` leaves whatever `permit` matched standing. So any evaluation error
  makes the answer carry `errors`, which the decision treats as a denial, naming the policies that failed.
* **Policy ids.** Cedar numbers policies as it parses them; the answer names them by their `@id`
  annotation, and a grant's link by the grant it is.

Only the engine's stable surface is used: `is_authorized`, `validate_policies`, policy sets and template
links. Not partial evaluation.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence

import cedarpy

from src.application.access import policy_model as m
from src.application.access.authorization import AccessRequest, PolicyAnswer
from src.application.access.default_policies import DEFAULT_POLICIES, ROLES, role_template_id
from src.application.access.grants import Grant
from src.application.access.policy_schema import current_schema
from src.domain.operation_resource import RepositoryResource

_ERRORING_POLICY = re.compile(r"policy `([^`]+)`")


class PolicySetInvalid(ValueError):
    """The policy text does not parse, or does not validate against the schema."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("; ".join(problems))


def _annotated_ids(policies: str) -> dict[str, str]:
    """Each parser-assigned policy id with the `@id` its policy carries."""
    try:
        document = json.loads(cedarpy.policies_to_json_str(policies))
    except ValueError as unparsable:
        raise PolicySetInvalid([str(unparsable)]) from unparsable
    return {
        assigned: str(policy.get("annotations", {}).get("id") or assigned)
        for section in ("staticPolicies", "templates")
        for assigned, policy in document.get(section, {}).items()
    }


def validated(policies: str, schema: str) -> None:
    """Raise `PolicySetInvalid` unless `policies` parse and validate against `schema`."""
    names = _annotated_ids(policies)
    result = cedarpy.validate_policies(policies, schema)
    if not result.validation_passed:
        raise PolicySetInvalid([_named(str(error), names) for error in result.errors])


def _named(text: str, names: dict[str, str]) -> str:
    return _ERRORING_POLICY.sub(lambda found: f"policy `{names.get(found.group(1), found.group(1))}`", text)


class CedarAuthorizer:
    """Answers from the shipped policies, `deployment_policies`, and the grants `grants()` returns now."""

    def __init__(
        self, grants: Callable[[], Sequence[Grant]], *, deployment_policies: str = "", schema: str | None = None,
    ) -> None:
        self._grants = grants
        self._schema_text = schema if schema is not None else current_schema()
        policies = f"{DEFAULT_POLICIES}\n{deployment_policies}"
        validated(policies, self._schema_text)
        self._names = _annotated_ids(policies)
        self._base = cedarpy.PolicySet.from_str(policies)
        self._schema = cedarpy.Schema.from_str(self._schema_text)

    def _linked(self) -> cedarpy.PolicySet:
        links = [
            {
                "template_id": role_template_id(grant.role),
                "new_id": grant.link_id,
                "values": {
                    "?principal": m.uid(m.USER if grant.subject_kind == "account" else m.GROUP, grant.subject_id),
                    "?resource": m.scope_uid(grant.scope),
                },
            }
            for grant in self._grants()
            if grant.role in ROLES
        ]
        return self._base.with_linked_batch(links) if links else self._base

    def answer(self, request: AccessRequest) -> PolicyAnswer:
        try:
            reference = request.resource()
        except ValueError:
            # The operation's identity is in its body, which is not read before the decision: decide it on
            # the engagement repository as a whole, the widest thing it could be about.
            reference = RepositoryResource("engagement")
        resource = m.resource_entities(reference, request.engagement)
        entities = [
            *m.principal_entities(
                request.principal_id, sorted(request.facts.groups), system_owner=request.facts.system_owner,
            ),
            *resource.entities,
        ]
        result = cedarpy.is_authorized(
            {
                "principal": m.uid(m.USER, request.principal_id),
                "action": m.uid(m.ACTION, request.operation_id),
                "resource": resource.resource,
                "context": {},
            },
            # As JSON text: the binding's signature takes plain dicts, and these are typed ones.
            self._linked(), json.dumps(_unique(entities)), self._schema,
        )
        return PolicyAnswer(
            permitted=bool(result.allowed),
            determining=tuple(self._names.get(reason, reason) for reason in result.diagnostics.reasons),
            errors=tuple(_named(error, self._names) for error in result.diagnostics.errors),
        )


def _unique(entities: Sequence[m.Entity]) -> list[m.Entity]:
    """One entity per uid: the same ancestor is named by the principal's side and the resource's."""
    seen: dict[tuple[str, str], m.Entity] = {}
    for item in entities:
        seen.setdefault((item["uid"]["type"], item["uid"]["id"]), item)
    return list(seen.values())

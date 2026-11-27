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

import hashlib
import importlib.metadata
import json
import re
from collections.abc import Mapping, Sequence

import cedarpy

from src.application.access import policy_model as m
from src.application.access.authorization import AccessRequest, PolicyAnswer, PrincipalFacts
from src.application.access.default_policies import DEFAULT_POLICIES, ROLES, role_template_id
from src.application.access.grants import Grant
from src.application.access.policy_schema import current_schema
from src.application.access.scope_mask import MASK_ACTIONS, Cell, MaskAction
from src.domain.identity.principal import PrincipalId
from src.domain.operation_resource import RepositoryResource

_ENGINE_VERSION = importlib.metadata.version("cedarpy")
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
    """Answers from the shipped policies, `deployment_policies`, and the grants a request's facts carry."""

    def __init__(self, *, deployment_policies: str = "", schema: str | None = None) -> None:
        self._schema_text = schema if schema is not None else current_schema()
        policies = f"{DEFAULT_POLICIES}\n{deployment_policies}"
        validated(policies, self._schema_text)
        self._names = _annotated_ids(policies)
        self._base = cedarpy.PolicySet.from_str(policies)
        self._schema = cedarpy.Schema.from_str(self._schema_text)
        #: What a cached answer of this adapter is an answer of: the policies, the schema and the engine.
        self.activation_id = hashlib.sha256(
            "\x00".join((policies, self._schema_text, _ENGINE_VERSION)).encode()
        ).hexdigest()[:24]

    def _linked(self, grants: Sequence[Grant]) -> cedarpy.PolicySet:
        links = [
            {
                "template_id": role_template_id(grant.role),
                "new_id": grant.link_id,
                "values": {
                    "?principal": m.uid(m.USER if grant.subject_kind == "account" else m.GROUP, grant.subject_id),
                    "?resource": m.scope_uid(grant.scope),
                },
            }
            for grant in grants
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
            self._linked(request.facts.grants), json.dumps(_unique(entities)), self._schema,
        )
        return self._answer(result)

    def _answer(self, result: cedarpy.AuthzResult) -> PolicyAnswer:
        return PolicyAnswer(
            permitted=bool(result.allowed),
            determining=tuple(self._names.get(reason, reason) for reason in result.diagnostics.reasons),
            errors=tuple(_named(error, self._names) for error in result.diagnostics.errors),
        )

    def answer_cells(
        self, principal_id: PrincipalId, facts: PrincipalFacts, cells: Sequence[Cell],
    ) -> Mapping[tuple[Cell, MaskAction], PolicyAnswer]:
        """Each cell's answer for reading and for writing, from one call to the engine."""
        asked = [(cell, action) for cell in cells for action in MASK_ACTIONS]
        collections = {cell: m.collection(cell.repository, cell.space, cell.kind, cell.artifact_type) for cell in cells}
        entities = [
            *m.principal_entities(principal_id, sorted(facts.groups), system_owner=facts.system_owner),
            *(item for collection in collections.values() for item in collection.entities),
        ]
        if not asked:
            return {}
        results = cedarpy.is_authorized_batch(
            [
                {
                    "principal": m.uid(m.USER, principal_id),
                    "action": m.uid(m.ACTION, action),
                    "resource": collections[cell].resource,
                    "context": {},
                }
                for cell, action in asked
            ],
            self._linked(facts.grants), json.dumps(_unique(entities)), self._schema,
        )
        return {question: self._answer(result) for question, result in zip(asked, results, strict=True)}


def _unique(entities: Sequence[m.Entity]) -> list[m.Entity]:
    """One entity per uid: the same ancestor is named by the principal's side and the resource's."""
    seen: dict[tuple[str, str], m.Entity] = {}
    for item in entities:
        seen.setdefault((item["uid"]["type"], item["uid"]["id"]), item)
    return list(seen.values())

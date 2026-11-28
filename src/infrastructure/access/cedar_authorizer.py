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
from src.application.access.activation import Activation, PolicySetInvalid
from src.application.access.authorization import AccessRequest, PolicyAnswer, PrincipalFacts
from src.application.access.default_policies import DEFAULT_POLICIES, role_template_id
from src.application.access.grants import Grant
from src.application.access.policy_schema import current_schema
from src.application.access.scope_mask import MASK_ACTIONS, Cell, MaskAction
from src.domain.identity.principal import PrincipalId
from src.domain.operation_resource import RepositoryResource

_ENGINE_VERSION = importlib.metadata.version("cedarpy")
_ERRORING_POLICY = re.compile(r"policy `([^`]+)`")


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


_ROLE_PREFIX = role_template_id("")


def role_templates(policies: str) -> tuple[str, ...]:
    """The roles a policy text defines: its templates named `role-<name>`, held to the shape a role has.

    A role is a `permit` over a principal slot and a resource slot — that is what an assignment fills in.
    A template under a role's name with another shape would be linked wrongly or not at all, and a
    `forbid` template would make an assignment take access away; both are refused. So is a policy id used
    twice, which is how a deployment's text would silently shadow a shipped role.
    """
    try:
        document = json.loads(cedarpy.policies_to_json_str(policies))
    except ValueError as unparsable:
        raise PolicySetInvalid([str(unparsable)]) from unparsable
    ids = [
        str(policy.get("annotations", {}).get("id") or assigned)
        for section in ("staticPolicies", "templates")
        for assigned, policy in document.get(section, {}).items()
    ]
    problems = [f"policy id `{name}` is used more than once" for name in sorted({i for i in ids if ids.count(i) > 1})]
    roles = []
    for policy in document.get("templates", {}).values():
        name = str(policy.get("annotations", {}).get("id") or "")
        if not name.startswith(_ROLE_PREFIX) or name == _ROLE_PREFIX:
            continue
        slots = (policy.get("principal", {}).get("slot"), policy.get("resource", {}).get("slot"))
        if policy.get("effect") != "permit" or slots != ("?principal", "?resource"):
            problems.append(
                f"policy `{name}` is named as a role and is not one: a role is a permit over "
                "`principal in ?principal` and `resource in ?resource`"
            )
            continue
        roles.append(name.removeprefix(_ROLE_PREFIX))
    if problems:
        raise PolicySetInvalid(problems)
    return tuple(sorted(roles))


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
        #: Every role an assignment may name: the shipped three, and those the deployment's text defines.
        self.roles = role_templates(policies)
        self._base = cedarpy.PolicySet.from_str(policies)
        self._schema = cedarpy.Schema.from_str(self._schema_text)
        self.activation = Activation(
            policy_digest=hashlib.sha256(policies.encode()).hexdigest()[:24],
            schema_digest=hashlib.sha256(self._schema_text.encode()).hexdigest()[:24],
            engine_version=_ENGINE_VERSION,
        )
        self.activation_id = self.activation.id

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
            if grant.role in self.roles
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
                request.principal_id, sorted(request.facts.groups),
                system_administrator=request.facts.system_administrator,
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
            *m.principal_entities(principal_id, sorted(facts.groups), system_administrator=facts.system_administrator),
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

"""The conformance suite of the policy engine binding (acceptance 3.1, 3.2, 3.3, 3.4, 3.7b; SC08).

Our own policies and the decisions we expect of them, run against the binding the lock pins. A release of
the binding that changes one of these decisions fails here, which is what makes a community binding
acceptable behind the port. The case that matters most is the last class: Cedar skips a policy whose
evaluation errors, a `forbid` included, and the adapter must not let that widen.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import pytest

from src.application.access.activation import PolicySetInvalid
from src.application.access.authorization import AccessRequest, PolicyAnswer, PrincipalFacts
from src.application.access.default_policies import ADMIN, DEFAULT_POLICIES, READER, WRITER
from src.application.access.grants import Grant
from src.application.access.policy_schema import SCHEMA_FILE, cedar_schema, current_schema
from src.application.operations import CATALOG
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE, GrantScope
from src.domain.identity.principal import PrincipalId
from src.domain.operation_resource import (
    AssuranceResource,
    ConfigurationResource,
    Deployment,
    RepositoryResource,
    ResourceReference,
)
from src.domain.repository.artifact_location import ARTIFACT_KIND_NAMES
from src.infrastructure.access.cedar_authorizer import CedarAuthorizer, validated

_ENG_A = GrantScope(engagement="ENG-A")
_ADA = PrincipalId("usr_ada")


def _answer(
    operation_id: str,
    resource: ResourceReference,
    *,
    grants: Sequence[Grant] = (),
    groups: frozenset[str] = frozenset(),
    administrator: bool = False,
    engagement: str = "ENG-A",
    policies: str = "",
) -> PolicyAnswer:
    authorizer = CedarAuthorizer(deployment_policies=policies)
    operation = CATALOG.by_id[operation_id]
    facts = PrincipalFacts(administrator, groups, tuple(grants))
    return authorizer.answer(
        AccessRequest(_ADA, facts, operation.action, operation_id, lambda: resource, engagement)
    )


def _grant(role: str, scope: GrantScope = _ENG_A, *, group: str | None = None) -> Grant:
    return Grant("group" if group else "account", group or _ADA, role, scope)


_AN_ENTITY = RepositoryResource("engagement", "entity", "APP@1.x")
_THE_ENTERPRISE = RepositoryResource("enterprise", "entity", "APP@1.x")


@dataclass(frozen=True)
class Case:
    name: str
    operation: str
    resource: ResourceReference
    grants: tuple[Grant, ...]
    permitted: bool
    administrator: bool = False
    groups: frozenset[str] = frozenset()
    engagement: str = "ENG-A"


_CASES = [
    # No role: nothing of an engagement, and still the deployment's own reads and the enterprise baseline.
    Case("nobody reads an engagement without a role", "entities_read_entity", _AN_ENTITY, (), False),
    Case("nobody writes without a role", "entities_update_entity", _AN_ENTITY, (), False),
    Case("everyone reads the ontology", "taxonomy_read_entity_taxonomy", Deployment(), (), True),
    Case("everyone reads the enterprise baseline", "entities_read_entity", _THE_ENTERPRISE, (), True),
    Case("nobody writes the enterprise baseline without a role", "admin_update_entity", _THE_ENTERPRISE, (), False),
    # The three roles.
    Case("a reader reads", "entities_read_entity", _AN_ENTITY, (_grant(READER),), True),
    Case("a reader does not write", "entities_update_entity", _AN_ENTITY, (_grant(READER),), False),
    Case("a writer reads", "entities_read_entity", _AN_ENTITY, (_grant(WRITER),), True),
    Case("a writer writes", "entities_update_entity", _AN_ENTITY, (_grant(WRITER),), True),
    Case("a writer does not administer", "viewpoints_create_viewpoint",
         ConfigurationResource("engagement", "viewpoint"), (_grant(WRITER),), False),
    Case("an admin administers inside the engagement", "viewpoints_create_viewpoint",
         ConfigurationResource("engagement", "viewpoint"), (_grant(ADMIN),), True),
    Case("an admin of an engagement does not administer the deployment", "access_list_accounts", Deployment(),
         (_grant(ADMIN),), False),
    Case("an admin role on the deployment itself still does not administer it", "access_list_accounts",
         Deployment(), (_grant(ADMIN, DEPLOYMENT_SCOPE),), False),
    # Scope.
    Case("a role on A is no role on B", "entities_read_entity", _AN_ENTITY, (_grant(READER),), False,
         engagement="ENG-B"),
    Case("a role on the deployment covers every engagement", "entities_update_entity", _AN_ENTITY,
         (_grant(WRITER, DEPLOYMENT_SCOPE),), True, engagement="ENG-B"),
    Case("a role on a space covers a collection in it", "entities_read_entity",
         RepositoryResource("engagement", "entity", "APP@1.x", space_id="core"),
         (_grant(READER, GrantScope("ENG-A", "core")),), True),
    Case("a role on a space does not cover another space", "entities_read_entity",
         RepositoryResource("engagement", "entity", "APP@1.x", space_id="other"),
         (_grant(READER, GrantScope("ENG-A", "core")),), False),
    Case("a role on a space does not cover content of no space", "entities_read_entity", _AN_ENTITY,
         (_grant(READER, GrantScope("ENG-A", "core")),), False),
    # Groups.
    Case("a role held by a group reaches its member", "entities_read_entity", _AN_ENTITY,
         (_grant(READER, group="grp_1"),), True, groups=frozenset({"grp_1"})),
    Case("and not a non-member", "entities_read_entity", _AN_ENTITY, (_grant(READER, group="grp_1"),), False),
    # System administrators, and with them a single-user installation, whose one user is one.
    Case("a system administrator reads", "entities_read_entity", _AN_ENTITY, (), True, administrator=True),
    Case("a system administrator writes", "entities_update_entity", _AN_ENTITY, (), True, administrator=True),
    Case("a system administrator administers", "access_list_accounts", Deployment(), (), True, administrator=True),
    Case("a system administrator reaches the assurance store", "assurance_read_node",
         AssuranceResource(node_id="HAZ@1"), (), True, administrator=True),
    # Assurance is not inside any engagement.
    Case("a writer of an engagement does not reach the assurance store", "assurance_read_node",
         AssuranceResource(node_id="HAZ@1"), (_grant(WRITER),), False),
]


@pytest.mark.parametrize("case", _CASES, ids=lambda case: case.name)
def test_the_shipped_policies_decide_as_expected(case: Case) -> None:
    answer = _answer(
        case.operation, case.resource, grants=case.grants, groups=case.groups, administrator=case.administrator,
        engagement=case.engagement,
    )

    assert answer.errors == ()
    assert answer.permitted is case.permitted


class TestAnAnswerNamesWhatDecidedIt:
    def test_a_grant_is_named_as_the_grant_it_is(self) -> None:
        answer = _answer("entities_read_entity", _AN_ENTITY, grants=(_grant(READER),))

        assert answer.determining == ("grant:account:usr_ada:reader:engagement:ENG-A",)

    def test_a_shipped_policy_is_named_by_its_id(self) -> None:
        answer = _answer("entities_read_entity", _AN_ENTITY, administrator=True)

        assert answer.determining == ("system-administrators-reach-everything",)


class TestAnOwnersForbidAlwaysWins:
    """Acceptance 3.4: a system administrator's `forbid` overrides a permit an assignment gives."""

    _FORBID = '''
    @id("nobody-writes-diagrams")
    forbid(principal, action in Action::"write", resource)
    when { resource is Collection && resource.kind == ArtifactKind::"diagram" };
    '''

    def test_the_forbid_overrides_the_assignments_permit_and_is_named(self) -> None:
        a_diagram = RepositoryResource("engagement", "diagram", "ARC@1.x")

        refused = _answer("diagrams_replace_diagram", a_diagram, grants=(_grant(WRITER),), policies=self._FORBID)
        allowed = _answer("entities_update_entity", _AN_ENTITY, grants=(_grant(WRITER),), policies=self._FORBID)

        assert not refused.permitted and refused.determining == ("nobody-writes-diagrams",)
        assert allowed.permitted

    def test_it_binds_a_system_administrator_too(self) -> None:
        refused = _answer(
            "diagrams_replace_diagram", RepositoryResource("engagement", "diagram", "ARC@1.x"), administrator=True,
            policies=self._FORBID,
        )

        assert not refused.permitted


class TestAPolicyTheSchemaDoesNotKnowIsRefused:
    """Acceptance 3.2: the schema is generated, and a policy is validated against it."""

    @pytest.mark.parametrize(
        ("policy", "names"),
        [
            ('permit(principal, action == Action::"entities_raed_entity", resource);', "entities_raed_entity"),
            ('permit(principal, action, resource) when { resource is Collection && '
             'resource.kind == ArtifactKind::"diagrm" };', "diagrm"),
            ('permit(principal, action, resource) when { resource is Collection && resource.status == "x" };',
             "status"),
            ("permit(principal, action, resource", ""),
        ],
    )
    def test_an_unknown_operation_kind_or_attribute_fails_validation(self, policy: str, names: str) -> None:
        with pytest.raises(PolicySetInvalid) as refused:
            CedarAuthorizer(deployment_policies=policy)

        assert names in str(refused.value)

    def test_a_validation_problem_names_the_policy_by_its_own_id(self) -> None:
        policy = '@id("my-typo") permit(principal, action == Action::"nope", resource);'

        with pytest.raises(PolicySetInvalid) as refused:
            CedarAuthorizer(deployment_policies=policy)

        assert "my-typo" in str(refused.value)

    def test_the_shipped_policies_validate(self) -> None:
        validated(DEFAULT_POLICIES, current_schema())

    def test_the_committed_schema_is_the_generated_one(self) -> None:
        """The drift check: a kind or an operation added without regenerating the schema fails here."""
        assert SCHEMA_FILE.read_text(encoding="utf-8") == current_schema(), (
            "src/application/access/access.cedarschema is stale. Regenerate it: "
            "uv run python -m src.application.access.policy_schema"
        )

    def test_a_changed_kind_table_changes_the_schema(self) -> None:
        with_a_new_kind = cedar_schema((*ARTIFACT_KIND_NAMES, "notebook"), CATALOG.by_id.values())

        assert with_a_new_kind != SCHEMA_FILE.read_text(encoding="utf-8")
        assert '"notebook"' in with_a_new_kind

    def test_every_operation_of_the_catalog_is_an_action_in_its_group(self) -> None:
        schema = current_schema()

        for operation in CATALOG.by_id.values():
            assert f'action "{operation.operation_id}" in ["{operation.action}"]' in schema


class TestAnEvaluationErrorIsReportedNotSwallowed:
    """Acceptance 3.7b (SC08). Old behaviour, and Cedar's own: the erroring `forbid` is skipped and the
    matching permit stands. The adapter reports the error; the decision turns it into a denial."""

    # Validates against the schema and overflows only when evaluated.
    _ERRORING_FORBID = '''
    @id("forbid-that-errors")
    forbid(principal, action, resource)
    when { resource is Collection && 9223372036854775807 + (if resource.type == "" then 1 else 2) > 0 };
    '''

    def test_the_engine_itself_would_permit(self) -> None:
        answer = _answer("entities_read_entity", _AN_ENTITY, grants=(_grant(READER),), policies=self._ERRORING_FORBID)

        assert answer.permitted is True, "Cedar skips the erroring forbid: this is what must not be acted on"

    def test_the_adapter_reports_the_error_naming_the_policy(self) -> None:
        answer = _answer("entities_read_entity", _AN_ENTITY, grants=(_grant(READER),), policies=self._ERRORING_FORBID)

        assert len(answer.errors) == 1
        assert "forbid-that-errors" in answer.errors[0]

    def test_the_decision_denies_and_names_it(self) -> None:
        from src.application.access.authorization import Denied, PrincipalFacts, decide
        from src.domain.identity.principal import Principal, SessionCredential

        class _Directory:
            def facts_of(self, _principal: Principal) -> PrincipalFacts:
                return PrincipalFacts(system_administrator=False, grants=(_grant(READER),))

        decision = decide(
            Principal(_ADA, SessionCredential("ses_1")), CATALOG.by_id["entities_read_entity"], lambda: _AN_ENTITY,
            directory=_Directory(),
            authorizer=CedarAuthorizer(deployment_policies=self._ERRORING_FORBID),
            engagement="ENG-A",
        )

        assert isinstance(decision, Denied)
        assert decision.reason == "policy_error"
        assert any("forbid-that-errors" in error for error in decision.determining)

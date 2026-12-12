"""The registered-step catalog for `arch-repair upgrade`.

One process-wide registry, populated explicitly at the bottom of this module (composition-
root style, matching `_ALL_ONTOLOGY_MODULES` in `app_bootstrap.py`) rather than by
self-registration on import — no import-order fragility, and a test can build a fresh
`StepRegistry()` with any subset of steps without touching module state. `DEFAULT_REGISTRY`
is what the CLI uses by default.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.application.repository_upgrade.ports import UpgradeStep
from src.application.repository_upgrade.steps.archimate_box_switches import ArchimateBoxSwitchesStep
from src.application.repository_upgrade.steps.archimate_type_boxes_stated import ArchimateTypeBoxesStatedStep
from src.application.repository_upgrade.steps.assurance_clearance_declaration import (
    AssuranceClearanceDeclarationStep,
)
from src.application.repository_upgrade.steps.c4_direction_rendering_option import C4DirectionRenderingOptionStep
from src.application.repository_upgrade.steps.connection_metadata_scan import ConnectionMetadataScanStep
from src.application.repository_upgrade.steps.default_document_types_ensure import DefaultDocumentTypesEnsureStep
from src.application.repository_upgrade.steps.default_schemata_ensure import DefaultSchemataEnsureStep
from src.application.repository_upgrade.steps.diagram_identity_keys import DiagramIdentityKeysStep
from src.application.repository_upgrade.steps.drawn_relations_bound import DrawnRelationsBoundStep
from src.application.repository_upgrade.steps.entity_list_names_elements import EntityListNamesElementsStep
from src.application.repository_upgrade.steps.group_meta_ontology_rename import GroupMetaOntologyRenameStep
from src.application.repository_upgrade.steps.modification_stamp_datetime import (
    ModificationStampDatetimeStep,
)
from src.application.repository_upgrade.steps.multiplicity_rename import MultiplicityRenameStep
from src.application.repository_upgrade.steps.node_artifact_assignment import NodeArtifactAssignmentStep
from src.application.repository_upgrade.steps.ordinal_enum_declaration import OrdinalEnumDeclarationStep
from src.application.repository_upgrade.steps.outgoing_source_long_form import OutgoingSourceLongFormStep
from src.application.repository_upgrade.steps.profile_reconciliation_scan import ProfileReconciliationScanStep
from src.application.repository_upgrade.steps.rendered_output_collection import RenderedOutputCollectionStep
from src.application.repository_upgrade.steps.schema_file_scan import SchemaFileScanStep
from src.application.repository_upgrade.steps.sequence_deactivate_source_rename import (
    SequenceDeactivateSourceRenameStep,
)
from src.application.repository_upgrade.steps.source_evidence_declarations import SourceEvidenceDeclarationsStep
from src.application.repository_upgrade.steps.specialization_declaration_scan import (
    SpecializationDeclarationScanStep,
)
from src.application.repository_upgrade.steps.specialization_value_declaration import (
    SpecializationValueDeclarationStep,
)
from src.application.repository_upgrade.steps.stale_slug_references import StaleSlugReferenceStep
from src.application.repository_upgrade.steps.unrecognized_structure import UnrecognizedStructureScanStep
from src.application.repository_upgrade.steps.unstated_property_rows import UnstatedPropertyRowsStep
from src.application.repository_upgrade.steps.view_derivation_machine_roots import (
    ViewDerivationMachineRootsStep,
)
from src.application.repository_upgrade.steps.viewpoint_application_scan import ViewpointApplicationScanStep
from src.application.repository_upgrade.steps.viewpoint_declaration_scan import ViewpointDeclarationScanStep
from src.application.repository_upgrade.steps.viewpoint_incident_traversal_stamp import (
    ViewpointIncidentTraversalStampStep,
)
from src.application.repository_upgrade.steps.viewpoint_selection_mode_stamp import (
    SelectionMode,
    ViewpointSelectionModeStampStep,
)
from src.application.repository_upgrade.steps.viewpoint_shipped_slug import ViewpointShippedSlugStep
from src.application.repository_upgrade.steps.viewpoint_style_value_upgrade import ViewpointStyleValueUpgradeStep
from src.domain.repository.repository_upgrade import StepIdentity

# Advanced when the shipped format surface grows enough that an already-upgraded repo
# should record it has been re-evaluated against the new contract. Step detection runs
# every time regardless, so this is a completeness stamp, not a gate: bumping it forces a
# re-stamp of a repo that had nothing else to migrate. "3" adds the full-UTC-datetime
# `last-updated` stamp on top of "2" (named attribute profiles, multiple specializations,
# connection metadata, AI-BOM default schemata). "4" adds ranked (`x-scale: ordinal`) attribute
# enums, which change how an existing repo's severity-like values sort. "5" adds the reference
# respelling a cascading rename now keeps current, which an older repo never had. "6" gives every
# diagram grouping an id of its own and keys an edge label by the relation it labels; a diagram in
# the earlier form is refused by verification until it is upgraded. "7" takes statements about a
# diagram's instances out of `entity-ids-used`, lists in `connection-ids-used` the model relations a
# body draws, and spells a connection file's `source-entity` long — each a form the verifier refuses.
# "8" renames a sequence message's `deactivate_target` to `deactivate_source`, the only name 0.13.0
# reads: a message still using the old one would no longer close the activation it closed.
# "9" takes `repo_roots` out of the parameters of a stored `viewpoint_execution` view derivation: a
# path of the machine that wrote the diagram, which 0.13.0 stopped reading and 0.14.0 stops storing.
# "10" removes the Properties rows whose value is empty: they state nothing, the write path has not
# written one since 0.13.0, and a file still carrying them made its first edit change the table too.
# "11" moves a C4 diagram's `diagram-entities._direction` to its `direction` rendering option, the only
# place 0.14.0 reads it: a diagram still stating the old key would be drawn left to right again.
# "12" declares the source-evidence block and `Lifecycle State` in the schemata a repository already
# holds for the structure and behaviour kinds and the ArchiMate relationships: a copy that predates them
# leaves the block unvalidated and the editor without its rows.
# "13" settles a repository viewpoint whose slug the product now ships: the catalogue refuses a slug two
# tiers define, so a copy saying what the shipped one says is removed, and one saying something else keeps
# its content under a `-local` slug that its applications, pins and forks are respelled to follow.
# "14" declares a role's `Assurance Clearance` in a role schema a repository already holds, checked against the
# TLP 2.0 levels: a copy that predates it leaves the attribute free text and the editor without its levels.
# "15" states both box switches (`layer_boxes`, `type_boxes`) `own` on an ArchiMate diagram that states a ruled
# grouping: the renderer reads the switches alone, and the grouping no longer turns computed boxes off by itself.
# "16" states `type_boxes: automatic` on every other ArchiMate diagram that states no type box switch: a new
# diagram computes no type box unless its author switches them on, and one drawn with them keeps them.
# "17" retypes a technology node's aggregation of an artifact to assignment, with every diagram recording it: the
# catalogue refuses the aggregation, which every earlier release permitted, and states deployment as assignment.
# "18" declares an entity's `specialization` as one slug or a list of them in an entity frontmatter schema a
# repository holds as an earlier release shipped it: a copy declaring a string warned W041 on every entity
# carrying two specializations, which is what the write path writes for them.
FORMAT_CONTRACT_VERSION = "18"


def stamped_by_a_newer_product(recorded: str) -> bool:
    """Whether *recorded* is a format contract later than the one this product writes.

    A contract that does not read as a number is not judged newer: the stamp has always been one,
    and a repository stamped otherwise was not stamped by any release.
    """
    return recorded.isdigit() and int(recorded) > int(FORMAT_CONTRACT_VERSION)


class StepRegistry:
    def __init__(self) -> None:
        self._steps: dict[str, UpgradeStep] = {}

    def register(self, step: UpgradeStep) -> None:
        if step.id in self._steps:
            raise ValueError(f"Upgrade step id already registered: {step.id!r}")
        self._steps[step.id] = step

    def steps(self) -> tuple[UpgradeStep, ...]:
        return tuple(self._steps.values())

    def step_identities(self) -> tuple[StepIdentity, ...]:
        return tuple(StepIdentity(id=s.id, version=s.version) for s in self._steps.values())


def build_registry(selection_resolutions: Mapping[str, SelectionMode] | None = None) -> StepRegistry:
    """The full step catalog. ``selection_resolutions`` parameterizes the
    selection-mode stamp with the operator's ``--resolve-selection`` choices."""
    registry = StepRegistry()
    registry.register(MultiplicityRenameStep())
    registry.register(SequenceDeactivateSourceRenameStep())
    registry.register(ViewDerivationMachineRootsStep())
    registry.register(UnstatedPropertyRowsStep())
    registry.register(C4DirectionRenderingOptionStep())
    registry.register(ArchimateBoxSwitchesStep())
    registry.register(ArchimateTypeBoxesStatedStep())
    registry.register(NodeArtifactAssignmentStep())
    registry.register(GroupMetaOntologyRenameStep())
    registry.register(DiagramIdentityKeysStep())
    registry.register(EntityListNamesElementsStep())
    registry.register(DrawnRelationsBoundStep())
    registry.register(UnrecognizedStructureScanStep())
    registry.register(SpecializationDeclarationScanStep())
    registry.register(ViewpointDeclarationScanStep())
    registry.register(ViewpointStyleValueUpgradeStep())
    registry.register(ViewpointIncidentTraversalStampStep())
    registry.register(ViewpointSelectionModeStampStep(selection_resolutions))
    registry.register(ViewpointShippedSlugStep())
    registry.register(SchemaFileScanStep())
    # Before the ensure step, which would otherwise report a schema this step brings in line as customised.
    registry.register(SourceEvidenceDeclarationsStep())
    registry.register(AssuranceClearanceDeclarationStep())
    registry.register(SpecializationValueDeclarationStep())
    registry.register(DefaultSchemataEnsureStep())
    registry.register(DefaultDocumentTypesEnsureStep())
    registry.register(OrdinalEnumDeclarationStep())
    registry.register(ProfileReconciliationScanStep())
    registry.register(ConnectionMetadataScanStep())
    registry.register(OutgoingSourceLongFormStep())
    registry.register(ViewpointApplicationScanStep())
    registry.register(ModificationStampDatetimeStep())
    registry.register(StaleSlugReferenceStep())
    registry.register(RenderedOutputCollectionStep())
    return registry


DEFAULT_REGISTRY = build_registry()

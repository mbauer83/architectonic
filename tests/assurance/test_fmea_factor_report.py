"""A failure mode's factor report — the read a factor judgement cannot be made without.

`assurance_set_fmea_factor` refuses a judgement with no `basis_digest`, and a judgement applies only
while that digest still matches the model inputs its derived value came from. The digest is computed,
never chosen, so a caller has to read it from somewhere — and through MCP there was nowhere: the
matrix is a REST/GUI surface, and `assurance_read_node` returned a failure mode without its factors.

Occurrence is what makes that a blocker rather than an inconvenience. It is asserted-only, with no
derived value to fall back on, so a judgement filed against a digest that never matched is retained
and never applies, and the row stays undecidable however carefully it was judged.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.assurance.fmea_failure_mode_read import FailureModeFactors, failure_mode_factors

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

ELEMENT = "APP@1777293133.OYEmP1"


@pytest.fixture()
def store(tmp_path: Path) -> Any:
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore
    from tests.support.assurance_store_template import provision_store

    db_path = tmp_path / "store.db"
    provision_store(db_path)
    built = SQLCipherAssuranceStore(db_path)
    built.unlock()
    # Every node records the analysis that produced it; one without provenance is repair-only, so a
    # fixture minting an unattributed node would exercise that guard rather than the report.
    analysis = str(built.create_analysis("Fixture analysis", "FMEA", tlp="TLP:WHITE"))
    built._fixture_analysis = analysis  # noqa: SLF001 — the fixture's own handle on its analysis
    controller = str(built.create_node(
        "control-structure-node", "Controller", analysis_id=analysis,
    ))
    built.register_arch_ref(controller, ELEMENT, "binds-to")
    yield built
    built.lock()


def _failure_mode(store: Any, *, with_hazard: bool = True) -> str:
    analysis = store._fixture_analysis  # noqa: SLF001
    node_id = str(store.create_node(
        "failure-mode", "Serves a result before the clearance check runs",
        failure_type="partial-function", analysis_id=analysis,
    ))
    store.register_arch_ref(node_id, ELEMENT, "binds-to")
    if with_hazard:
        loss = str(store.create_node("loss", "Disclosure", analysis_id=analysis))
        store.update_node(loss, attributes={"severity": "major"})
        hazard = str(store.create_node(
            "hazard", "Readable outside the gate", analysis_id=analysis,
        ))
        store.add_edge(node_id, hazard, "leads-to")
        store.add_edge(hazard, loss, "leads-to")
    return node_id


def _report(store: Any, node_id: str, *, assembled: bool = True) -> dict[str, object]:
    """The report as a caller with the architecture model in hand sees it.

    `assembled=True` rather than the default empty basis, and the distinction is the point: an
    assembled basis that cites nothing about this element publishes a digest a judgement can be held
    against, while a basis nobody could read publishes `UNGROUNDED_BASIS` and the write refuses it.
    Staged the second way, every test below would have been recording judgements that could never
    apply — the state `FailureModeCell.basis_digests` calls undecidable for good.
    """
    from src.application.assurance.fmea_architecture import ArchitectureBasis

    found = failure_mode_factors(
        node_id, store=store, policy=AssuranceExposurePolicy("TLP:RED", True),
        read_basis=lambda: ArchitectureBasis(assembled=assembled),
    )
    assert isinstance(found, FailureModeFactors)
    return found.report()



class TestTheReportCarriesWhatAJudgementNeeds:
    def test_every_factor_publishes_a_basis_digest(self, store: Any) -> None:
        report = _report(store, _failure_mode(store))
        factors = report["factors"]
        assert isinstance(factors, dict)

        for name in ("severity", "detectability"):
            assert factors[name]["basis_digest"], f"{name} publishes no digest to record against"
        # Occurrence is derived from nothing; a judgement about it cites the evidence rows instead (B128).
        assert factors["occurrence"]["basis_digest"] == ""
        evidence = report["occurrence_evidence"]
        assert isinstance(evidence, dict)
        assert all(row["digest"] for row in evidence["rows"]) and evidence["rows"]

    def test_it_says_whether_an_occurrence_is_even_being_asked_for(self, store: Any) -> None:
        """Where occurrence cannot change the band the field is not offered, and a caller that
        asserted one anyway would be answering a question nobody asked."""
        report = _report(store, _failure_mode(store))

        assert isinstance(report["occurrence_is_requested"], bool)

    def test_it_names_the_next_action(self, store: Any) -> None:
        report = _report(store, _failure_mode(store))

        assert isinstance(report["next_action"], str)

    def test_it_reports_the_element_and_guideword_the_row_belongs_to(self, store: Any) -> None:
        report = _report(store, _failure_mode(store))

        assert report["element_id"] == ELEMENT
        assert report["guideword"] == "partial-function"


def _record(store: Any, node_id: str, factor: str, value: str, **basis: object) -> object:
    from src.application.assurance.fmea_factors import RecordFactorRequest, record_factor_assessment

    return record_factor_assessment(
        RecordFactorRequest(
            node_id=node_id, factor=factor, value=value, justification="one report in two years of operation",
            author="analyst", basis_digest=str(basis.get("basis_digest", "")),
            cited_facts=basis.get("cited_facts"),  # type: ignore[arg-type]
        ),
        store=store,
        archive=_NullArchive(),  # type: ignore[arg-type]
    )


def _ticked_all(report: dict[str, object]) -> dict[str, str]:
    evidence = report["occurrence_evidence"]
    assert isinstance(evidence, dict)
    return {str(row["kind"]): str(row["digest"]) for row in evidence["rows"]}


class TestRecordingAgainstThePublishedDigestApplies:
    def test_an_occurrence_citing_the_rows_it_read_becomes_the_effective_value(self, store: Any) -> None:
        """The end-to-end contract: read the rows, cite them, and the judgement holds."""
        node_id = _failure_mode(store)
        _record(store, node_id, "occurrence", "unlikely", cited_facts=_ticked_all(_report(store, node_id)))

        after = _report(store, node_id)["factors"]
        assert isinstance(after, dict)
        assert after["occurrence"]["value"] == "unlikely"
        assert after["occurrence"]["basis"] == "asserted"

    def test_the_rationale_and_the_cited_rows_can_be_read_back(self, store: Any) -> None:
        """The write path refuses a value with no rationale, because a band with no stated reason
        is the number that gets argued about in a review; it is read back with what it rests on."""
        node_id = _failure_mode(store)
        cited = _ticked_all(_report(store, node_id))
        _record(store, node_id, "occurrence", "unlikely", cited_facts=cited)

        after = _report(store, node_id)["factors"]
        assert isinstance(after, dict)
        assert after["occurrence"]["assessment"] == {
            "value": "unlikely",
            "author": "analyst",
            "justification": "one report in two years of operation",
            "cited_facts": sorted(cited),
            "awaits_review": False,
        }

    def test_a_derived_value_reports_no_judgement_because_nobody_made_one(self, store: Any) -> None:
        node_id = _failure_mode(store)

        factors = _report(store, node_id)["factors"]

        assert isinstance(factors, dict)
        assert factors["severity"]["assessment"] is None

    def test_a_judgement_against_a_made_up_digest_never_applies(self, store: Any) -> None:
        """Why the digest cannot be invented when a caller has no way to read it."""
        node_id = _failure_mode(store)
        _record(store, node_id, "detectability", "very-high", basis_digest="not-a-real-digest")

        after = _report(store, node_id)["factors"]
        assert isinstance(after, dict)
        assert after["detectability"]["basis"] == "derived-superseding-an-assessment"

    def test_an_occurrence_citing_a_row_as_it_was_not_read_never_applies(self, store: Any) -> None:
        node_id = _failure_mode(store)
        cited = {kind: "not-the-row-it-read" for kind in _ticked_all(_report(store, node_id))}
        _record(store, node_id, "occurrence", "unlikely", cited_facts=cited)

        after = _report(store, node_id)["factors"]
        assert isinstance(after, dict)
        assert after["occurrence"]["value"] is None
        assert after["occurrence"]["basis"] == "absent"


class TestAnUnboundFailureModeHasNoRowButHasFactors:
    def test_it_reports_its_factors_and_says_it_is_unbound(self, store: Any) -> None:
        """A failure mode names the thing that fails; unbound, there is no row to place it in. Its
        severity and detectability still derive from the assurance graph, and a judgement about it
        still needs a digest, so the report states the factors and why no grid shows it."""
        node_id = str(store.create_node(
            "failure-mode", "Unbound", failure_type="no-function",
            analysis_id=store._fixture_analysis,  # noqa: SLF001
        ))

        report = _report(store, node_id)

        assert report["placement"] == "unbound"
        assert report["element_id"] is None
        assert report["occurrence_evidence"] is None


class _NullArchive:
    def append(self, *_args: object, **_kwargs: object) -> None:
        return None


class TestAReportWithNoArchitectureModel:
    """The state a bridge run standalone is in, and what it must not offer."""

    def test_occurrence_offers_no_rows_to_cite(self, store: Any) -> None:
        report = _report(store, _failure_mode(store), assembled=False)
        factors = report["factors"]
        assert isinstance(factors, dict)

        assert factors["occurrence"]["basis_digest"] == ""
        evidence = report["occurrence_evidence"]
        assert isinstance(evidence, dict)
        assert evidence["rows"] == []

    def test_the_store_derived_factors_still_publish_real_digests(self, store: Any) -> None:
        """They derive from the assurance graph, which is present either way — so a severity
        correction is still recordable on a standalone bridge."""
        from src.domain.assurance.fmea_factors import is_grounded

        factors = _report(store, _failure_mode(store), assembled=False)["factors"]
        assert isinstance(factors, dict)

        assert is_grounded(str(factors["severity"]["basis_digest"]))
        assert is_grounded(str(factors["detectability"]["basis_digest"]))

    def test_an_occurrence_resting_on_no_fact_is_recorded_and_applies(self, store: Any) -> None:
        """Operating experience needs no model: ticking nothing is legitimate on a standalone bridge."""
        node_id = _failure_mode(store)
        _record(store, node_id, "occurrence", "unlikely", cited_facts={})

        after = _report(store, node_id, assembled=False)["factors"]
        assert isinstance(after, dict)
        assert after["occurrence"]["value"] == "unlikely"

    def test_one_resting_on_rows_does_not_apply_while_nobody_can_read_them(self, store: Any) -> None:
        node_id = _failure_mode(store)
        _record(store, node_id, "occurrence", "unlikely", cited_facts=_ticked_all(_report(store, node_id)))

        after = _report(store, node_id, assembled=False)["factors"]
        assert isinstance(after, dict)
        assert after["occurrence"]["value"] is None


class TestEveryReaderHoldsAJudgementToTheSamePicture:
    """B128: the digest is of the whole store, so a reader who sees part of it publishes the one a reader who
    sees everything does, and the verifier, which reads the whole store, agrees with both."""

    def _with_a_withheld_loss(self, store: Any) -> str:
        node_id = _failure_mode(store)
        analysis = store._fixture_analysis  # noqa: SLF001
        hazard = next(e["target_id"] for e in store.list_edges() if e["source_id"] == node_id)
        loss = str(store.create_node("loss", "Withheld loss", analysis_id=analysis, tlp="TLP:RED"))
        store.update_node(loss, attributes={"severity": "catastrophic"})
        store.add_edge(hazard, loss, "leads-to")
        return node_id

    def _digests(self, store: Any, node_id: str, ceiling: str) -> dict[str, str]:
        from src.application.assurance.fmea_architecture import ArchitectureBasis

        found = failure_mode_factors(
            node_id, store=store, policy=AssuranceExposurePolicy(ceiling, True),
            read_basis=lambda: ArchitectureBasis(assembled=True),
        )
        assert isinstance(found, FailureModeFactors)
        factors = found.report()["factors"]
        assert isinstance(factors, dict)
        return {name: str(factors[name]["basis_digest"]) for name in ("severity", "detectability")}

    def test_a_reader_with_a_limited_view_publishes_the_whole_store_s_digest(self, store: Any) -> None:
        node_id = self._with_a_withheld_loss(store)

        assert self._digests(store, node_id, "TLP:AMBER") == self._digests(store, node_id, "TLP:RED")

    def test_a_judgement_made_with_a_limited_view_says_so(self, store: Any) -> None:
        from src.application.access.clearance import AssuranceReach
        from src.application.assurance.reader_reach import reaching_with

        node_id = self._with_a_withheld_loss(store)
        digest = self._digests(store, node_id, "TLP:AMBER")["severity"]
        with reaching_with(lambda: AssuranceReach(ceiling="TLP:AMBER", clearance="TLP:AMBER")):
            _record(store, node_id, "severity", "major", basis_digest=digest)
        everything = _failure_mode(store)
        _record(store, everything, "occurrence", "unlikely", cited_facts={})

        judged = _report(store, node_id)["factors"]
        assert isinstance(judged, dict)
        assert judged["severity"]["assessment"]["limited_view"] is True
        unlimited = _report(store, everything)["factors"]
        assert isinstance(unlimited, dict)
        assert "limited_view" not in unlimited["occurrence"]["assessment"]

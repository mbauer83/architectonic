"""The closed vocabulary of error codes the REST surface may return."""

from __future__ import annotations

from typing import Literal, TypeAlias

#: Every code this surface may return. Closed: a new failure mode is a new member here plus a
#: details DTO in ``ERROR_DETAIL_TYPES``, which is what keeps the union honest.
ErrorCode: TypeAlias = Literal[
    # generic, mapped from a bare HTTPException by status
    "bad_request",
    "forbidden",
    "not_found",
    "conflict",
    "validation_error",
    "write_rejected",
    "internal_error",
    # assurance store and signal gating
    "assurance_store_locked",
    "signal_mutation_denied",
    "invalid_vex_assessment",
    # assurance analysis aggregate
    "analysis_method_mismatch",
    "analysis_not_empty",
    "entity_in_use",
    "provenance_immutable",
    "provenance_required",
    "invalid_participation",
    "node_legacy_invalid",
    # A read withheld because the node is classified above the session's TLP ceiling. Distinct from
    # `classification_not_publishable`, which refuses to *publish* an argument outside the store:
    # this one refuses to show a node to a session, and a client acts on it differently — the first
    # is fixed by changing what is published, the second by opening a session cleared for the tier.
    # Only the MCP surface emits it today; REST filters above-ceiling nodes before they reach a
    # response, so it declares no details DTO.
    "classification_ceiling_exceeded",
    # assurance graph shape — each carries data a caller acts on differently, which is why they are
    # members rather than instances of `conflict`
    "duplicate_edge",
    "illegal_connection_type",
    "not_a_failure_mode",
    "traversal_time_budget_exceeded",
    # A viewpoint execution that produced an answer the caller cannot use. Members rather than
    # `bad_request`, for the reason the group above gives: each carries a bound the caller can act
    # on, and the GUI renders a distinct, actionable state per code. They arrived as `bad_request`
    # until 0.2.0, so that surface was unreachable and the raw envelope reached the screen.
    "diagram_render_limit",
    "binding_cardinality_violation",
    # Kept a member rather than folded into `validation_error`: it carries the list of types the
    # analysis *does* project to, and a field error can only render that as prose. A client offering
    # the alternatives needs them as data.
    "unknown_diagram_type",
    # Same reasoning, one surface over: the guidance catalogue is fixed, so an unknown topic names no
    # resource — and the reply is worth more as the list of topics that do exist than as prose.
    "unknown_guidance_topic",
    # A GSN diagram leaves the confidential store, so publishing one is refused when the argument's
    # effective classification does not permit it. It carries that classification, because the caller's
    # next question is always "how sensitive?" and prose cannot be ranked.
    "classification_not_publishable",
    # the deployment lacks a prerequisite — a statement about the server, not about the request, so
    # neither `conflict` nor `validation_error` describes it
    "not_configured",
    # viewpoint authoring
    "viewpoint_referenced",
    # A request body larger than its operation accepts, refused before it is read. It carries the
    # limit, because the caller's remedy is to send less and it has to know how much less.
    "request_too_large",
    # An answer larger than its operation's response budget, refused rather than sent. It carries the
    # budget, the size and the arguments that narrow the answer, because the caller's remedy is to ask
    # for less — a smaller page, fewer fields, the summary — and it has to know which it may.
    "response_too_large",
    # A caller asked for more than a deployment that serves accounts allows it at once or in a minute:
    # heavy operations per principal, writes per token or session. Answered `429` with `Retry-After`; the
    # details carry the same wait and which limit it was, because MCP answers in band and has no header.
    "rate_limited",
    # A git operation that reaches the remote was refused for want of a credential. It names the
    # protocol and the remote, so a client can ask for the right secret, and never carries one.
    "git_credentials_required",
    # No usable credential: not logged in, a session that has ended, a token that is unknown, expired or
    # revoked, or a login that was refused. One code for all of them, and no details: which of them it
    # was is not the caller's to learn.
    "unauthenticated",
    # A write whose content carries a personal access token. Nothing was stored. No details: the token
    # is not echoed back.
    "credential_in_content",
    # A space was to hold content groups another space holds already. It names each and the space
    # holding it, as data: the page shows where a group is before offering to move it.
    "space_member_placed",
    # A write that would regenerate a picture drawn by hand, without saying to give it up. A member rather
    # than `validation_error`: an editor words the refusal from what the hand drew — boxes, elements,
    # relations, a direction — and offers to keep the picture or to draw it, which prose naming a field of
    # the request cannot be turned into.
    "drawn_by_hand",
    # A decision on a review of the enterprise repository that was not made, naming the changes it concerns.
    "review_moved", "not_open", "main_moved", "needs_missing",
    "needs_rejected", "does_not_verify", "reason_required", "remainder_mismatch", "relation_split", "not_droppable",
]

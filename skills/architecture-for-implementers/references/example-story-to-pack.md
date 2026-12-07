# Worked example: from a story that names a decision, with no cited file

The same small repository as `example-context-pack.md`, except that no element cites any file,
and the repository holds two standards: general coding guidelines, and a payment integration
standard that links the adapter.

**Task:** "PAY-142: make failed card payments retry five times instead of three. Background: the
decision *Retry Payments With Backoff*." The change is in `src/payments/retry.py`.

## The reads

```
artifact_query_search_artifacts(query="retry backoff", include_record_types=["documents"], limit=5)
artifact_query_list_artifacts(source_path="src/payments/retry.py", include_record_types=["entities", "connections"])
artifact_query_read_artifact(artifact_id=…, detail="full")
artifact_query_read_artifact(artifact_id=…, detail="full")
artifact_query_find_connections_for(entity_id=…, fields=["source_name", "target_name", "conn_type", "content_snippet"])
artifact_query_viewpoint(action="execute", slug="element-dependencies", parameters={"anchor": "…"}, limit=15, fields=["name", "type", "anchor_modeled_distance"])
artifact_query_search_artifacts(query="coding guidelines", include_record_types=["documents"], artifact_type="standard", limit=5)
artifact_query_read_artifact(artifact_id=…, section="Specification")
artifact_query_read_artifact(artifact_id=…, section="Specification")
```

1. The story names the decision, so that is resolved first: two words of its title find it first
   among documents.
2. The path is cited nowhere: one signal fewer, not the end.
3. Its full read links the element it is about; that element is the anchor.
4. The element's full read lists what cites it: the decision, and a standard (`doc_type`
   `standard`), which is the guideline specific to the anchor.
5. Its direct relations give the requirement, the data and the dependent, with their reasons.
6. The anchored viewpoint widens the neighbourhood, nearest first, and adds the outcome behind the
   requirement.
7. The general search finds the coding guidelines that apply to all code.
8. Both guidelines are read at their `Specification`. Nine reads, within the budget.

## The pack, stated before any code

> Anchor: **Payment Gateway Adapter**, because the decision the story names links it (model).
> Confidence: high. The file `src/payments/retry.py` is not cited in the model, so the link from
> code to element is inferred from the story.
> - Decision **Retry Payments With Backoff** (accepted, named by the story): at most three
>   retries. The task contradicts it.
> - Realises **Retry Failed Payments** (model, direct relation), which serves **Fewer Lost Sales**
>   (model, viewpoint, two steps away).
> - Accesses **Payment Attempt** (model, direct relation).
> - **Checkout Service** depends on it (model, direct relation); longer retries lengthen its wait.
> - Guideline **Payment Integration Standard** (cites the adapter): every retry against the card
>   provider sends the same idempotency key. Applied: the key is made once per charge, before the
>   loop, and sent on all five attempts.
> - Guideline **General Coding Guidelines** (applies to all code): log every caught exception
>   with the identifier of what failed. Applied: each caught provider failure is logged with the
>   charge id.

After the change: the revised retry limit is a decision, so it goes back as a revision of the
decision record, routed to its owner; the citation of `src/payments/` on the adapter is offered so
the next task finds it by path. Where the key is made and how the loop is split are below the
adapter's granularity, and stay in the code and the commit message.

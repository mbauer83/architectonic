# Worked example: from a story that names a decision, with no cited file

The same small repository as `example-context-pack.md`, except that no element cites any file.

**Task:** "PAY-142: make failed card payments retry five times instead of three. Background: the
decision *Retry Payments With Backoff*." The change is in `src/payments/retry.py`.

## The reads

```
artifact_query_list_artifacts(source_path="src/payments/retry.py", include_record_types=["entities", "connections"])
artifact_query_search_artifacts(query="retry backoff", include_record_types=["documents"], limit=5)
artifact_query_read_artifact(artifact_id=…, detail="full")
artifact_query_read_artifact(artifact_id=…, detail="full")
artifact_query_find_connections_for(entity_id=…, fields=["source_name", "target_name", "conn_type", "content_snippet"])
artifact_query_viewpoint(action="execute", slug="element-dependencies", parameters={"anchor": "…"}, limit=15, fields=["name", "type", "anchor_modeled_distance"])
```

1. The path is cited nowhere: one signal fewer, not the end.
2. The story names the decision, so it is found by two words of its title among documents.
3. Its full read links the element it is about; that element is the anchor.
4. The element's full read confirms the decision cites it.
5. Its direct relations give the requirement, the data and the dependent, with their reasons.
6. The anchored viewpoint widens the neighbourhood, nearest first, and adds the outcome behind the
   requirement. Six reads; the budget was not needed.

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

After the change: offer to cite `src/payments/` on the adapter so the next task finds it by path,
and route the contradicted decision to its owner.

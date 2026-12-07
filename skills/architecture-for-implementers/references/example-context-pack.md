# Worked example: the context pack for one change

A small repository: a component that cites `src/payments/`, the requirement it realises and the
outcome that requirement serves, the data it accesses, the component it serves, and one accepted
decision that cites it.

**Task:** "Make failed card payments retry five times instead of three." The change is in
`src/payments/retry.py`.

## The reads

```
artifact_query_list_artifacts(source_path="src/payments/retry.py", include_record_types=["entities", "connections"])
artifact_query_read_artifact(artifact_id=…, detail="full")
artifact_query_read_artifact(artifact_id=…, section="Decision")
artifact_query_find_connections_for(entity_id=…, fields=["source_name", "target_name", "conn_type", "content_snippet"])
artifact_query_find_neighbors(entity_id=…, traversal="derived", max_hops=2)
```

1. The listing finds the component through the directory it cites: the file itself is not named
   in the model, and need not be.
2. The full read names the decision that cites the component in `referenced_in_documents`; the
   second read takes only that decision's `Decision` section.
3. The direct relations give the requirement, the data and the dependent, each with its reason.
4. The derived read adds the outcome behind the requirement.

## The pack, stated before any code

> **Payment Gateway Adapter** (cites `src/payments/`).
> - Realises **Retry Failed Payments**, which serves the outcome **Fewer Lost Sales**.
> - Decision **Retry Payments With Backoff** (accepted): retries with backoff, at most three
>   times. The task contradicts it: five retries needs the decision revisited, not only the code.
> - Accesses **Payment Attempt**.
> - **Checkout Service** depends on it (served by it); longer retries lengthen its wait.
> - Everything here is draft except the decision.

The change bends an accepted decision, so after it is built the feedback is a revised decision
or a candidate for the architect, not a silent code change.

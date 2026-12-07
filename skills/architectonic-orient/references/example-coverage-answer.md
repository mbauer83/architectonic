# Worked example: a coverage question from a product owner

A small repository: three payment requirements, and one component that realises two of them.

**Asked:** "Which of our payment requirements are actually built, and which are not?"

## The reads

```
artifact_query_search_artifacts(query="payment", artifact_type="requirement", limit=5, fields=["name"])
artifact_query_viewpoint(action="execute", slug="motivation-coverage", parameters={"scope": ["requirement"], "gaps_only": true})
artifact_query_find_connections_for(entity_id=…, direction="inbound", conn_type="archimate-realization", fields=["source_name"])
```

1. The search names the three requirements. One noun, a type filter and a small limit: the
   question itself is not a search term.
2. The coverage viewpoint answers the verdict. Read `trace_table.rows`, one row per requirement
   with its `verdict`; with `gaps_only` they are the gaps alone, and `filtered_rows` counts them.
   The `entities` list beside it holds every requirement in scope, gap or not, so it is not the
   answer.
3. For each requirement that is covered, its inbound realisations name what builds it.

## The answer given

> Two of the three payment requirements are realised in the model: **Retry Failed Payments** and
> **Show Payment Receipts**, both by the **Payment Gateway Adapter**. **Refund Payments Within One
> Day** has nothing that realises it yet. All three are still drafts. The model records what is
> designed to realise a requirement, not whether the code ships today.

No ids, no type names beyond "requirement", the status stated, and one sentence on what the model
cannot say.

# Ingesting an SBOM from a build pipeline

A pipeline posts the bill of materials it built to the backend over REST, once per shipped
artifact, to the architecture element that artifact is.

What the pipeline needs:

- the backend's address, and the engagement in it: with several engagements served, every address
  carries `/e/<engagement>/`;
- a personal access token made on the **Access tokens** page by a person with a clearance and the
  `assurance-writer` role, with write access and access to the assurance store, kept as a pipeline
  secret; it is sent as `Authorization: Bearer <token>`;
- the element's id (an unspecialised or service component, a node, or system software).

```yaml
# GitHub Actions
- name: Send the SBOM to Architectonic
  env:
    ARCH_URL: ${{ vars.ARCH_URL }}            # e.g. https://arch.example.com/e/payments
    ARCH_ANCHOR: ${{ vars.ARCH_ANCHOR }}      # e.g. APP@1712870400.AbCdEf.payment-gateway
    ARCH_TOKEN: ${{ secrets.ARCH_TOKEN }}
  run: |
    jq --arg run "$GITHUB_RUN_ID" '{bom: ., request_id: $run, source: "ci"}' sbom.cdx.json \
      | curl --fail-with-body -sS -X POST \
          "$ARCH_URL/api/assurance/arch-artifacts/$ARCH_ANCHOR/security-snapshots" \
          -H "Authorization: Bearer $ARCH_TOKEN" \
          -H "Content-Type: application/json" \
          --data-binary @-
```

The body takes `bom` (the CycloneDX document), and optionally `vulnerabilities` (OSV records),
`request_id` and `source`, as the MCP tool does. The same `request_id` with the same body answers the
first outcome and writes nothing, so a re-run job is harmless; with a different body it is refused as
a conflict. The answer's `status` says what happened.

Refusals worth handling: 401 without a valid token; 403 when the token does not reach the
assurance store or its owner may not write it; 422 `validation_error` when the BOM or the element is
refused (the field errors say which) or the request names a key the route does not declare; 409
`conflict` when the `request_id` was used before with another body.

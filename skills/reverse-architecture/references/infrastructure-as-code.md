# Reading infrastructure as code into the model

Read this when the source is Terraform, Pulumi, CloudFormation, Bicep, Helm or similar. The
product's guidance decides the type of every element:
`artifact_authoring_guidance(filter=["technology"])` and `artifact_authoring_guidance(filter=["common"])`.
What follows is judgment for the cases where that guidance leaves a choice open.

Read every file of the project and the sibling projects it refers to; shared DNS, identity and
networking often live in a neighbouring directory. Resolve computed names to their values.

## What becomes what

| In the code | In the model | Notes |
|---|---|---|
| a resource group, an account or project used as a boundary, an identity perimeter | `grouping` | a scope, not a node; members are linked to it by `archimate-aggregation` |
| a cloud region | `location` | when the region matters: data residency, recovery, separate traffic. One per region, not one per environment. Availability zones are a property of what spans them |
| a managed cluster | `technology-node` | the cluster includes its orchestration layer; model the runtime apart only when a question is about its version or API |
| a node pool | `device` | named after the pool as the code names it |
| a database server, a storage account or bucket, a managed platform service | `system-software` | a file or package inside a store is an `artifact` only when a question is about that file |
| a service principal or managed identity | `system-software` | an `application-component` when it delivers behaviour users see; say so when unsure |
| a public address or ingress endpoint | `technology-interface` | address and host name as properties; `archimate-serving` from the ingress to the interface |
| a DNS zone | `communication-network` | its records as a property list |

## How much

- **Many alike.** Thirty databases on one server are one `system-software` with the databases
  listed in its properties. One of them becomes an `artifact` of its own when an application
  component connects to it or a question is about it alone.
- **Environments.** Model once, with the environment in the properties, unless environments differ
  in structure and not only in size.
- **Leave out** state backends and their locks, role assignments, tags, lifecycle rules,
  diagnostic settings, and networks wholly managed inside a cluster or platform module; their
  address ranges are properties of the cluster or region.
- **Properties worth keeping:** region, size or tier, version, availability configuration, node
  counts. Names say what the thing is for ("Production Kubernetes Cluster"), not what the module
  is called.

## What an operations reader usually needs from the pictures

Network segments where they matter, load balancers and what they front, fixed addresses and
ranges, DNS zones and main host names, regions, external dependencies, the infrastructure
resources themselves, and the traffic paths with direction and protocol. Offer diagrams that cover
these; the person chooses.

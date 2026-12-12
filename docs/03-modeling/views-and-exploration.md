# Views & Exploration

The same artifact store is browsable several ways. Each view is available in the GUI for
people and as structured data through the MCP and REST surfaces for agents.

&nbsp;

## Overview

The home view summarizes the workspace: engagement versus enterprise counts, and breakdowns
by domain and connection type. It is the fastest way to confirm what a repository contains
and which tier you are looking at.

![Overview / home view](../media/overview.png)

&nbsp;

## List view

A filterable, sortable table of entities (and parallel list views for documents and a grid
for diagrams). Filter by domain, type, status, and keyword; full-text search narrows the
list as you type.

Every list surface carries the same **tier facet** — `All · Engagement · Enterprise`
(viewpoints add their built-in `module` tier) — persisted in the URL as `?tier=`, so a
copied link restores the exact tier you were looking at. Rows show a uniform tier badge,
and the enterprise tier is browsed through the same views rather than a separate section.
Engagement collections (groups) apply only outside the Enterprise tier; selecting
Enterprise clears the active collection.

Columns sort by clicking their header — ascending, descending, then back to the repository's
own order. **Name, Type, Domain, Status, and Last modified are ordered by the backend over the
whole filtered population**, before the page is cut, so "most recently changed" means the most
recent in the repository and not merely on the page you happen to be on. The **Connections**
column is the exception: its in/sym/out counts are computed for the loaded rows, so its header
says *this page only* rather than implying more than it can deliver. **Last modified** shows the
UTC instant an artifact was last written (hover for the exact stamp), or "—" for an artifact that
carries none.

![Entities list view with filters](../media/entities-list.png)

&nbsp;

## Repository workflow & status

The top bar's right side is the **workflow/status cluster**: a repository status chip
plus a **Changes** menu. The chip reports the working state — including a warning when
the enterprise working branch is behind its remote — and the menu holds every workflow
verb in one place: *Save engagement changes*, *Save enterprise changes*, *Submit for
review*, *Discard working branch* / *Discard submission*, and *Promote to enterprise*.
Nouns live in the left navigation; verbs live here. The cluster is fail-closed: until
the backend has confirmed what the current session is allowed to do, no verb is
offered — a connectivity or status failure can never present an action that would be
rejected. The save/submit/promote semantics behind these verbs are described in
[Git sync & promotion](../reference/git-sync-promotion.md).

The menu also says when the engagement clone or the enterprise clone is ahead of or behind
the branch it tracks, as last fetched. An enterprise clone with unpublished commits on
`main` shows *Unpublished enterprise commits*: enterprise sync does not pull into it until
those commits are pushed or dropped. REST (`GET /api/sync/status`) and MCP
(`artifact_query_sync_status`) give the same counts as `upstream` on each repository.

&nbsp;

## Treemap

A space-filling map of entities, sized and grouped so the shape of a repository is visible
at a glance — which domains and types dominate, and where the gaps are. Drill in to focus a
domain or type.

![Treemap view of entities](../media/treemap.png)

&nbsp;

## Search

Full-text search across every artifact family (entities, connections, diagrams, documents,
scratchpads) with relevance ranking. Results carry enough metadata to act on without a second
round-trip. System-managed bookkeeping artifacts (such as the cross-repository reference proxies
created by promotion) never appear in results — search surfaces only content someone authored.

**Searching by meaning.** Where a deployment enables it, a second retriever finds artifacts whose
wording differs from the query but whose meaning matches, and the two result lists are fused so a
term match and a meaning match compete on one ranking rather than one being appended to the other.
It is off by default and needs a model asset acquired once; see
[`storage.read_model.semantic_search`](../reference/configuration.md#configsettingsyaml--backend).
Nothing about the search surface changes when it is off, and nothing about what is indexed changes
when it is on: the same artifacts are searched either way.

**A title you type is a title you find.** An artifact whose name matches what you searched for ranks
first, across every family rather than within one, so an entity and a diagram sharing a name arrive
together at the head rather than the diagram waiting behind every entity. A scratchpad is findable by
its own name, not only through the notes it holds.

![Search view](../media/search.png)

&nbsp;

## Graph exploration

Relationships are first-class. The graph explorer starts from any entity and lets you walk
the connection graph interactively: *what connects to this, and how many hops to reach that
concept?* Expand a node to pull in its neighbours, follow specialization / composition /
aggregation hierarchies, and trace cross-domain dependencies that would otherwise stay
implicit.

![Graph exploration](../media/graph-explore.gif)

The graph draws the relationships of the entity you started from and of every node you have
expanded. Check **Relations between neighbours** in the toolbar to draw **every relationship among
the entities it is showing** as well, including those between two neighbours. Either way, two people
looking at the same set of nodes see the same graph, whatever order they clicked in. A graph opened
from a viewpoint draws every relationship the viewpoint returns, and the checkbox is not offered.

The checkbox's position is part of the view's address (`?neighbours=shown`), as the filter is. A
reload or the back button keeps it, a link you send shows the graph as you had it, and an
exploration opened fresh starts with the relationships between neighbours left out.

### Flow

Select a node and press **Animate** in the panel beside the graph. Dots travel along the
relationships the node reaches, from each relationship's source to its target. A relationship
without a direction, such as an association, pulses along its whole line. Where the cluster layout
draws several relationships along one shared line, their dots move together.

With the flow on, **Incoming** and **Outgoing** set how far it follows the relationships from the
selected node: none, 1 step, 2 steps, or all. The flow follows what is drawn, so the filter and the
**Relations between neighbours** checkbox decide which relationships it can run along.

The flow stays on across selections until it is switched off, and the choice is remembered in the
browser together with the one on a diagram's **Reading** panel
([Reading a diagram](diagramming.md#reading-a-diagram)). In a browser that asks for reduced motion
the flow is not offered and none is drawn, even one switched on earlier; the arrowheads show the
direction. The graph does not fade what the selection does not reach, as a diagram does.

### Filtering

The filter keeps a dense graph readable. **Filter** sits above the
canvas and offers only the values actually present in the graph you have loaded, so the choices
follow your exploration: expand a node that brings in a new domain and that domain joins the list.

The values on offer are the ones present in **what is currently drawn**, so the facets follow each
other: exclude an element type and a relationship carried only by those elements stops being
offered; exclude a relationship type and an element type reachable only through it stops being
offered. A value you have excluded stays on the list, struck through, because that is how you put it
back — every exclusion can be undone, and **Clear** lifts them all at once.

Values are grouped by what they classify — elements and relationships — and within that by the
levels the meta-ontology declares. For ArchiMate that is domain, entity type and specialization on
the element side, and relationship type and specialization on the relationship side. A different
meta-ontology declaring a different chain is offered its own levels, under its own labels; the
filter reads what each level says about where its values come from rather than knowing any level by
name.

Selecting a value excludes it. An element that is hidden takes its relationships with it, since a
line to a node that is not drawn says nothing. The reverse holds too: excluding a relationship type
also removes the elements it leaves with nothing to show, so filtering down to one kind of
relationship gives you that structure rather than that structure surrounded by unconnected boxes.

Excluding a relationship type also removes anything it **cuts off from the element you are
exploring** — not only elements left with nothing, but whole clusters left with no surviving path
back. The graph explorer is a walk: everything on it arrived by being reachable from your subject,
and the radial layout places elements by hop distance from it. A cluster with no path back has no
hop distance, so leaving it on screen draws it as though it were one hop further out than
everything else.

Two things are never removed this way. An element that had no relationships to begin with stays,
since the filter took none from it. And the element you are exploring stays, whatever you exclude —
it is the subject of the view.

Because the consequence is not proportional to the cause — excluding one relationship type can take
a third of the graph with it — the control reports how much survives: `Filter · 1 excluded · 22 of
27 shown`.

The collapsed control always reports what it is doing — `Filter · 3 excluded`, with **Clear** beside
it — so a graph is never quietly incomplete. (Clear empties the filter; the viewport's **Reset**,
top right, re-frames the graph. They are different controls and say so.)

The selection lives in the address (`?hide=entity_type:driver`), which makes a filtered graph a link
you can send. Nothing is removed from the model; only from the picture.

For agents, the same traversal is available through `artifact_query_find_neighbors` and
`artifact_query_find_connections_for` — see [Interfaces & MCP](interfaces-and-mcp.md).

&nbsp;

## Entity detail and connection authoring

Opening an entity shows its full content, properties, and connections grouped into
**incoming**, **symmetric**, and **outgoing**. Each connection type the ontology permits for
this entity gets its own row with a **+** to add a connection and an inline **×** to remove
one, so relationships are authored where the entity lives rather than in a separate editor.
The permitted target types come straight from the connection ontology, so the editor only
offers links the verifier will accept.

![Entity detail for the Architecture Backend: the connection editor with per-type rows, and the assurance lens reporting this element's worst failure-mode priority alongside how many guidewords remain unexamined](../media/entity-detail.png)

### Where an entity appears

Below the connections, the page lists what refers to this entity, with links: the **documents** that
reference it and where inside them, the **diagrams** that draw it with their type and status, and the
**scratchpads** whose notes point at it. A section is absent when nothing of that kind refers to it.

The same three lists come back from the MCP read tools, so an agent asking where an entity is used
gets the answer the page shows rather than having to search for it.

---

*Next: [Diagramming →](diagramming.md)*

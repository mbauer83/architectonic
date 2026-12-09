---
name: reverse-architecture
description: >
  Use first, before reading any file, when an existing system is to be understood from its sources
  and brought into an Architectonic model: application code, infrastructure as code (Terraform,
  Pulumi, CloudFormation, Bicep, Helm) and the project's own documentation. "Model this codebase",
  "reverse-engineer the services in this repository", "what is the architecture of this repository,
  put it in the model", "map this Terraform into the model", "the infrastructure changed, update
  the model", "does the model still match the code", "model the decisions in our docs". Not for
  implementing a change, or for adding elements somebody describes without a source to read.
---

# Modelling an existing system from its sources

The sources are the evidence: code, infrastructure definitions, and what the project wrote about
itself. Often there is no story and no model yet. The work is reading a lot to find the few things
worth modelling, saying how sure you are of each, and writing them where the person wants them.

Two other skills do part of it, loaded at the step that needs them: `architectonic-orient` to see
what the model already holds, and `architecture-modelling` to decide type, level and name and to
write elements, relations and diagrams. `references/change-routes.md` says how a change is saved
or proposed to the enterprise.

## Agree how to work, first

Three things are the person's to decide. Ask what is not already plain, in one message.

- **What the model is for.** The questions it should answer, and who will read it. They decide
  what is worth modelling. With no stated purpose, aim for the system's deployable units, its
  major parts, the external systems it talks to, its main services and the decisions its
  documentation states.
- **How far each step goes.** Small steps with feedback are the default, and what to assume when
  the person has not said: propose, hear the answer, write, go on. Only when the person asks for
  larger steps or a full pass, go further on your own and
  include diagrams, so that there is something to look at and react to. The depth of a first model
  is theirs to set.
- **Where it goes.** The repository and the group the content belongs in.
  `artifact_query_stats` lists the groups in use; propose one, or a new group for a system the
  model does not hold yet, and ask.

## Reading the sources

Read structure before code, and code to test a guess, not to find one.

1. **What the project says about itself:** README, architecture and design notes, decision
   records, the contributing guide.
2. **What is built and deployed:** build files, container and deployment definitions,
   infrastructure as code. They name the deployable units (binaries, images, services, jobs),
   which are the first candidates for components.
3. **Entry points and the dependencies between top-level packages.** A package is a major part
   when it owns a responsibility and the documentation names it, or it has its own
   configuration, interface or storage. Most packages are not.
4. **What it talks to:** external systems, protocols, stores and queues, from configuration,
   client libraries and network code.
5. **What it does:** the services it offers, from its interfaces and documentation, and the
   processes a reader would name. `architecture-modelling` says at which level behaviour is
   modelled; one element per function in the code is below it.
6. **What was decided:** decisions the documentation states, and those the shape of the code
   shows, such as a plugin interface or a storage engine. A decision found in a document is cited
   from there. A decision you infer is offered as an inference, never written as the project's
   own.

For infrastructure as code, read `references/infrastructure-as-code.md`.

**Other connected sources.** A tracker, a wiki or a chat workspace may be connected to the session
and may hold design discussions, incident notes or decisions. Do not search them on your own. Say
which are connected and could be relevant, propose what you would look for, and ask for pointers:
a space, a project, an epic, a channel. Search them unasked only when the person has asked for a
fully automatic pass.

## What the model already holds

With `architectonic-orient`: the elements that already cite this repository
(`artifact_query_list_artifacts(source_repository="https://github.com/acme/shop.git")`), and for
each thing you mean to model, whether it exists under this or another name. Update before creating.
An element found only outside the engagement is enterprise content, and an edit of it is recorded
as a change (`references/change-routes.md`).

## Proposing

Present what you would write before writing it, in a form the person can correct:

- each new element by name and kind, with the sources it rests on and how sure you are: **stated**
  in the documentation, **evident** in the structure, or **inferred**;
- each update to an existing element, and what changes;
- the relations, and the diagrams with who each is for and what it answers.

In small steps, wait for the answer. In a larger pass the person asked for, write what is stated
or evident, write inferred elements as `draft`, list them apart in the report, and ask then.
Keep a first model small enough to read: a reader should take in its top level at a glance.

## Writing

Load `architecture-modelling` for the writing itself. What this work adds:

- **Cite the source** on every element and relation read from code, in its properties:
  `Source Repository` (the address the repository is cloned from), `Source Revision` (the full
  commit hash that was read, never a branch or tag) and `Source Paths` (files, directories ending
  in `/`, or a line range such as `deploy/cluster.tf#L12-L48`, which needs the revision). The same
  three keys go in a relation's metadata. A grouping names its source in its summary. The verifier
  reports a revision or paths without a repository (W051), a range without a revision (W052) and
  a path it cannot read (W053).
- **A file is evidence for an element, never a reason for one.** Model what a reader will look up
  and cite the files that show it.
- **Decisions found in the project's documents** become decision records with the status the
  project gives them, citing the elements they bind.
- **Verify** with `artifact_verify(repo_scope="engagement")`, report by element name with GUI
  addresses, and give the address of each diagram so the person can look at it. Save only when
  asked, with a message naming the repository and revision that were read.

## Keeping the model in line with the sources

- **The sources changed.** Find the elements citing the changed paths with
  `artifact_query_list_artifacts(source_path="infra/", include_record_types=["entities", "connections"])`,
  which matches citations of a file and of every directory above it. Compare, and propose an
  update per element that cites the new commit as its `Source Revision`. A resource that is gone
  is a `deprecated` element or a removal; ask which. Do not recreate what exists.
- **The model and the code disagree.** Do not edit the model to match the code silently. For each
  disagreement say what the model states, what the code shows and where. Either may be the one
  that is wrong. Where the model's side was a decision, prepare it for the people who decide,
  with `architecture-decisions`.
- **Code that needs to change** is `architecture-for-implementers`.

## What is not on every surface

Reading sources is done in the agent's own workspace and has no counterpart in the GUI or on REST.
Everything written here goes through the same writes the GUI and REST offer, and the source
citation is among the properties shown on an element's page.

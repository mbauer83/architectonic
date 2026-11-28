"""The policies and role templates the product ships: what holds before any deployment writes its own.

Three things are granted to everyone who is admitted — and nothing else is granted without a role:

* the deployment's own reads (the ontology, guidance, catalogues), which describe the product, not a model;
* reading the enterprise baseline, which is shared reference content. A deployment that wants it narrower
  forbids it in its own policy set.

System administrators reach everything: in a single-user installation the one user is one, so this is what
that installation has always allowed.

A role is a template linked to a principal and a scope. `reader` reads; `writer` reads and writes; `admin`
also administers what lies inside the scope it was granted on — never the deployment itself, whose
administration is the system administrators'.
"""

from __future__ import annotations

from typing import Final

READER: Final = "reader"
WRITER: Final = "writer"
ADMIN: Final = "admin"
ROLES: Final = (READER, WRITER, ADMIN)


def role_template_id(role: str) -> str:
    return f"role-{role}"


DEFAULT_POLICIES: Final = '''\
@id("system-administrators-reach-everything")
permit(principal in Group::"system-administrators", action, resource);

@id("everyone-reads-the-deployment")
permit(principal, action in Action::"read", resource == Deployment::"deployment");

@id("everyone-reads-the-enterprise-baseline")
permit(principal, action in Action::"read", resource in Repository::"enterprise");

@id("role-reader")
permit(principal in ?principal, action in Action::"read", resource in ?resource);

@id("role-writer")
permit(principal in ?principal, action in [Action::"read", Action::"write"], resource in ?resource);

@id("role-admin")
permit(
  principal in ?principal,
  action in [Action::"read", Action::"write", Action::"administer"],
  resource in ?resource
) unless { resource is Deployment };
'''

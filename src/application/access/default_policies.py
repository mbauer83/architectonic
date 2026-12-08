"""The policies and role templates the product ships: what holds before any deployment writes its own.

Three things are granted to everyone who is admitted — and nothing else is granted without a role:

* the deployment's own reads (the ontology, guidance, catalogues), which describe the product, not a model;
* reading the enterprise baseline, which is shared reference content. A deployment that wants it narrower
  forbids it in its own policy set.

System administrators reach everything but the reserved resources — the assurance store's content and the
enterprise review: in a single-user installation the one user is one, so this is what that installation has
always allowed, and that user gives themselves the role a reserved resource takes.

A role is a template linked to a principal and a scope. `reader` reads; `writer` reads and writes; `admin`
also administers what lies inside the scope it was granted on — never the deployment itself, whose
administration is the system administrators'.

**The assurance store is reached by clearance, and by nothing else.** No ordinary role, and not being a
system administrator, reads it: a `reader` on the deployment given to every member of staff must not be
everyone's TLP:RED. A clearance role (`clearance-green`, `clearance-amber`, `clearance-red`, one per level
of the order above TLP:WHITE) reads the store up to its level; `assurance-writer` writes it, and what it
writes is held to the writer's clearance where the write is made. A principal's clearance is the highest
level the policies let it read the store at (`access.clearance`). Unlocking and locking the store are system
administrators' alone, whatever role a deployment's own policies give.

**What engagements propose to the enterprise repository is reviewed by `enterprise-maintainer`**, a role given on
the deployment like a clearance: it reads the open reviews and accepts or rejects what they carry, and the server
merges with the deployment's enterprise credential. No ordinary role reaches the review, wherever it is given — a
writer in every engagement writes those engagements, not the enterprise's decisions. Nor does being a system
administrator, as for the assurance store: the enterprise's decisions are taken by those given write access to
them. An administrator may give themselves the role, and the other administrators are told
(`self_clearance`).
"""

from __future__ import annotations

from typing import Final

from src.domain.assurance.classification import TLP_ORDER

READER: Final = "reader"
WRITER: Final = "writer"
ADMIN: Final = "admin"
ASSURANCE_WRITER: Final = "assurance-writer"
ENTERPRISE_MAINTAINER: Final = "enterprise-maintainer"


def role_template_id(role: str) -> str:
    return f"role-{role}"


def clearance_role(level: str) -> str:
    """The shipped role that reads the assurance store up to `level`: `TLP:AMBER` → `clearance-amber`."""
    return "clearance-" + level.removeprefix("TLP:").lower().replace("+", "-")


#: Every level a clearance can be granted for; TLP:WHITE is what any clearance reads anyway.
CLEARANCE_LEVELS: Final = TLP_ORDER[1:]

#: The roles that reach the assurance store. The store belongs to the deployment, so they are given on the
#: deployment only: given on an engagement or a space they would read as access and reach nothing. Which
#: engagements' items a holder reads comes from their ordinary roles (7.5).
DEPLOYMENT_ONLY_ROLES: Final = frozenset({
    ASSURANCE_WRITER, ENTERPRISE_MAINTAINER, *(clearance_role(level) for level in CLEARANCE_LEVELS),
})

#: The level each clearance role reads the store up to: `clearance-amber` → `TLP:AMBER`.
CLEARANCE_ROLE_LEVELS: Final = {clearance_role(level): level for level in CLEARANCE_LEVELS}

#: Every role the product ships.
ROLES: Final = (
    READER, WRITER, ADMIN, ASSURANCE_WRITER, *(clearance_role(level) for level in CLEARANCE_LEVELS),
    ENTERPRISE_MAINTAINER,
)

_ASSURANCE = "resource is AssuranceStore || resource is Analysis"
#: What no ordinary role reaches, and being a system administrator does not: the assurance store, and the
#: enterprise review. Each is reached only through the roles that name it.
_RESERVED = f"{_ASSURANCE} || resource is EnterpriseReview"


def _clearance_template(level: str) -> str:
    readable = ", ".join(f'"{each}"' for each in TLP_ORDER[: TLP_ORDER.index(level) + 1])
    return f'''
@id("{role_template_id(clearance_role(level))}")
permit(principal in ?principal, action in Action::"read", resource in ?resource)
when {{
  (resource is AssuranceStore && [{readable}].contains(resource.tlp)) ||
  (resource is Analysis && [{readable}].contains(resource.tlp))
}};
'''


_POLICIES: Final = f'''\
@id("system-administrators-reach-everything")
permit(principal in Group::"system-administrators", action, resource) unless {{ {_RESERVED} }};

@id("only-system-administrators-unlock-the-assurance-store")
forbid(principal, action in [Action::"assurance_reload_store", Action::"assurance_assign_engagement"], resource)
unless {{ principal in Group::"system-administrators" }};

@id("everyone-reads-the-deployment")
permit(principal, action in Action::"read", resource == Deployment::"deployment");

@id("everyone-reads-the-enterprise-baseline")
permit(principal, action in Action::"read", resource in Repository::"enterprise");

@id("role-reader")
permit(principal in ?principal, action in Action::"read", resource in ?resource) unless {{ {_RESERVED} }};

@id("role-writer")
permit(principal in ?principal, action in [Action::"read", Action::"write"], resource in ?resource)
unless {{ {_RESERVED} }};

@id("role-admin")
permit(
  principal in ?principal,
  action in [Action::"read", Action::"write", Action::"administer"],
  resource in ?resource
) unless {{ resource is Deployment || {_RESERVED} }};

@id("{role_template_id(ASSURANCE_WRITER)}")
permit(principal in ?principal, action in Action::"write", resource in ?resource) when {{ {_ASSURANCE} }};

@id("{role_template_id(ENTERPRISE_MAINTAINER)}")
permit(principal in ?principal, action in [Action::"read", Action::"write"], resource in ?resource)
when {{ resource is EnterpriseReview }};
'''

DEFAULT_POLICIES: Final = _POLICIES + "".join(_clearance_template(level) for level in CLEARANCE_LEVELS)

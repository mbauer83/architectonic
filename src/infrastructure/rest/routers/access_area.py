"""Every router of the access area, in the order they are mounted.

One list, so the application mounts the area without naming its parts, and a part added here is mounted.
"""

from __future__ import annotations

from fastapi import APIRouter

from src.infrastructure.rest.routers.access import router as state_and_session
from src.infrastructure.rest.routers.access_account_names import router as account_names
from src.infrastructure.rest.routers.access_accounts import router as accounts
from src.infrastructure.rest.routers.access_assignments import router as assignments
from src.infrastructure.rest.routers.access_assurance_transport import router as assurance_transport
from src.infrastructure.rest.routers.access_change_history import router as change_history
from src.infrastructure.rest.routers.access_changes import router as changes
from src.infrastructure.rest.routers.access_client_grants import router as client_grants
from src.infrastructure.rest.routers.access_deployment import router as deployment
from src.infrastructure.rest.routers.access_explanation import router as explanation
from src.infrastructure.rest.routers.access_groups import router as groups
from src.infrastructure.rest.routers.access_oauth import router as oauth
from src.infrastructure.rest.routers.access_password_link_validity import router as password_link_validity
from src.infrastructure.rest.routers.access_password_links import router as password_links
from src.infrastructure.rest.routers.access_policies import router as policies
from src.infrastructure.rest.routers.access_roles import router as roles
from src.infrastructure.rest.routers.access_sessions import router as sessions
from src.infrastructure.rest.routers.access_spaces import router as spaces
from src.infrastructure.rest.routers.access_sso import router as single_sign_on
from src.infrastructure.rest.routers.access_tokens import router as tokens

ACCESS_ROUTERS: tuple[APIRouter, ...] = (
    state_and_session, sessions, tokens, client_grants, accounts, account_names, roles, assignments, policies,
    groups, single_sign_on, oauth, spaces, password_links, password_link_validity, assurance_transport, deployment,
    changes, change_history, explanation,
)

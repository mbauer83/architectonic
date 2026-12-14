# Accounts and Access: Configuration

A backend runs in one of two modes. Without accounts it serves one person on the machine it runs
on. With accounts it serves several people over a network: each logs in or presents a personal
access token, and a role decides what each may read and write.

This page lists every setting of the `auth:` section of `config/settings.yaml`, the secret a
deployment with accounts needs, and the settings that decide which network addresses reach the
backend.

- [The two modes](#the-two-modes)
- [The identity pepper](#the-identity-pepper)
- [The first system administrator](#the-first-system-administrator)
- [Every `auth.*` setting](#every-auth-setting)
- [Which addresses reach the backend](#which-addresses-reach-the-backend)
- [Scenarios](#scenarios)
- [Network postures](#network-postures)
- [Roles, groups and spaces](#roles-groups-and-spaces)
- [Attaching an engagement](#attaching-an-engagement)
- [Single sign-on](#single-sign-on)
- [MCP clients](#mcp-clients)
- [Commits and who made them](#commits-and-who-made-them)
- [Command-line tools and the stdio bridges](#command-line-tools-and-the-stdio-bridges)
- [Backup and restore](#backup-and-restore)

&nbsp;

## The two modes

| `auth.mode` | Who is served | Where it may listen |
| --- | --- | --- |
| `none` (default) | One local user, who owns everything. No login, no tokens. | The loopback address only, unless the deployment opts in with `--allow-remote-without-auth`. |
| `required` | Accounts. Every request needs a session or a token. | Any address. |

Switching an installation to `required` takes three steps: provide
[the identity pepper](#the-identity-pepper), set the mode with its public origin, and create
[the first system administrator](#the-first-system-administrator).

```yaml
auth:
  mode: required
  transport: https
  public_origin: https://arch.example.org
```

&nbsp;

## The identity pepper

Session ids and personal access tokens are stored as keyed hashes. The key is the identity
pepper: a secret that is not in the identity store, so a copy of the store alone yields no usable
session or token.

A backend with `auth.mode: required` does not start without it. It is given as a file, named by
the environment variable `ARCH_IDENTITY_PEPPER_FILE`. The value itself in an environment variable
(`ARCH_IDENTITY_PEPPER`) is refused, because the environment of a process is readable by its child
processes and by `docker inspect`.

Create it once and keep it for the life of the deployment:

```bash
install -d -m 0700 secrets
head -c 48 /dev/urandom | base64 > secrets/identity-pepper
chmod 0400 secrets/identity-pepper
```

It needs at least 32 characters. Keep it outside the volume or directory that holds the identity
store, and include it in the deployment's secret backup. If it is lost or replaced, every session
and token stops working; accounts and passwords are unaffected, so people log in again and make
new tokens.

Where to set the variable:

| Deployment | How |
| --- | --- |
| Docker Compose | Put the file in `./secrets` as `identity-pepper` and set `ARCH_IDENTITY_PEPPER_FILE=/run/secrets/identity-pepper` in `.env`, as for the other secrets in [Docker Compose Deployment](docker-compose.md#secrets-are-files). |
| A service on a host | Keep the file outside the workspace, readable only by root, and hand it to the service as a credential (below). |
| A local checkout | Keep the file outside the workspace, for example `~/.config/architectonic/identity-pepper` with mode `0400`, and export `ARCH_IDENTITY_PEPPER_FILE` with its path in the shell that starts `arch-backend`. |
| An installation updated from 0.12 | See [below](#an-installation-updated-from-012). |

Under systemd, the unit loads the file as a credential, which only the service can read, and names
it to the backend:

```ini
[Service]
User=arch
LoadCredential=identity-pepper:/etc/architectonic/identity-pepper
Environment=ARCH_IDENTITY_PEPPER_FILE=%d/identity-pepper
ExecStart=/opt/architectonic/.venv/bin/arch-backend --host 0.0.0.0
```

The same variable must be set for `arch-identity`, which reads the same store. In a container,
`docker compose exec app arch-identity …` inherits it.

### An installation updated from 0.12

A 0.12 installation has no pepper and needs none: after the update it runs with `auth.mode: none`
as before. Accounts start when `auth.mode` is set to `required`, and that first start needs the
pepper. Before it:

1. Create the pepper file as above, in the place the table names for your kind of installation.
2. Set `ARCH_IDENTITY_PEPPER_FILE` where the backend and `arch-identity` read it.
3. Set `auth.mode`, `auth.transport` and `auth.public_origin`, and start the backend. It creates the
   identity store and the revocation journal on that start.
4. Create [the first system administrator](#the-first-system-administrator).

In a Docker deployment, `docker-compose.yml` mounts the identity store and the revocation journal on
volumes of their own, `arch-identity` and `arch-identity-journal`. A compose file kept from 0.12
has neither; take the current one, or add both volumes as it does.

&nbsp;

## The first system administrator

A system administrator administers the deployment: its accounts, their roles, and the tokens of others. A
deployment with accounts always has at least one. The first is created on the
machine itself:

```bash
arch-identity init-administrator --login <name>          # asks for the password
```

In a container: `docker compose exec app arch-identity init-administrator --login <name>`.

When no system administrator can log in any more, the same command line recovers one:

```bash
arch-identity recover-administrator --login <name>
```

It creates the account or resets its password, and every system administrator is shown at their next
login that this was done, and by which operating-system user.

An account signs in with its e-mail address or its login name. The first system administrator has
no address until one is given to it, and signs in with the login name it was created with. An address
names one account: one that another account already has is refused when an account is created or
changed, and an identity provider's first sign-in with such an address creates no account. An address
that is another account's login name signs neither in; each still signs in with its login name.

Passwords have 15 to 128 characters. No character classes are required. A password is refused if it
is one of the most common passwords (a bundled list of about 11,000), or if it contains the account's
login name, its display name, the product's name or the host name of `auth.public_origin`. Case does
not matter, and a word shorter than four characters is not looked for. The pages that set a password
state these conditions under the field.

&nbsp;

## Every `auth.*` setting

| Setting | Default | Meaning |
| --- | --- | --- |
| `auth.mode` | `none` | `none` or `required`. Any other value stops the backend at start. |
| `auth.transport` | `https` | `https` or `http`: how browsers reach the deployment. It decides the session cookie's attributes and is never guessed from a request. Under `http` the login page and every page state that the connection is not encrypted. |
| `auth.public_origin` | — | Required with `mode: required`: `scheme://host[:port]` as browsers address the deployment. Its scheme must match `auth.transport`. A state-changing request from a session must name exactly this origin. |
| `auth.session_idle_minutes` | `30` | A session ends after this long without a request. |
| `auth.session_absolute_hours` | `12` | A session ends this long after login, however active. |
| `auth.login_failure_limit` | `10` | Consecutive wrong passwords from one client address after which that address's logins to the account are refused. At most 100. See [below](#wrong-passwords). |
| `auth.login_lock_minutes` | `15` | How long those logins stay refused after the address's last wrong password. |
| `auth.client_networks` | `[]` | Address ranges (CIDR) from which requests are accepted. Empty means no restriction. See [below](#which-addresses-reach-the-backend). |
| `auth.trusted_proxies` | `[]` | Addresses or ranges of reverse proxies whose forwarding header is believed. |
| `auth.client_address_header` | `X-Forwarded-For` | The header a trusted proxy reports the client address in. |
| `auth.identity_store` | `.arch/identity/` in the workspace | Directory (or file) of the identity store. |
| `auth.breached_passwords` | — | A directory of range files of passwords exposed in breaches. A password listed there is refused. See [below](#breached-passwords). |
| `auth.revocation_journal` | `.arch/identity-journal/` in the workspace | Directory of the revocation journal. Keep it on a different volume than the identity store. |
| `auth.token_default_days` | `30` | Lifetime of a token whose owner states none. |
| `auth.token_max_days` | `90` | Longest lifetime a token may be given. At most 90. |
| `auth.deactivated_retention_days` | `90` | After this long, a disabled account's name, e-mail address and password hash are removed. |
| `auth.decision_log_retention_days` | `180` | How long the decision log keeps an entry. |
| `auth.revocation_journal_retention_days` | as long as backups | How long revocation journal entries are kept. Unset, they are kept for `auth.declared_backup_retention_days`, or for good where that is unset too. |
| `auth.declared_backup_retention_days` | — | How long the deployment keeps backups of the identity store. The backend warns at start when the journal is kept for less. |
| `auth.oidc_issuer` | — | The issuer URL of an OpenID Connect provider. Set together with `auth.oidc_client_id`, it adds single sign-on to the login page. See [Single sign-on](#single-sign-on). |
| `auth.oidc_client_id` | — | The client id this deployment is registered under at the provider. |
| `auth.oidc_label` | `Single sign-on` | What the login page calls the provider. |
| `auth.oidc_scopes` | `openid`, `profile`, `email` | The scopes asked for. Add the one your provider needs to release the groups claim. |
| `auth.oidc_groups_claim` | `groups` | The claim of the ID token that lists the user's groups at the provider. |
| `auth.oidc_group_mapping` | `{}` | Provider group → name of a local group. Groups not named here are ignored. |
| `auth.oidc_may_grant_system_administration` | `False` | Whether a mapped group that makes its members system administrators may be entered through the provider. |
| `auth.oidc_leeway_seconds` | `120` | The clock difference tolerated when an ID token's validity is checked. At most 120. |
| `auth.oidc_required_acr` | `[]` | Authentication context classes. When set, the login asks the provider for them, and an ID token whose `acr` is none of them is refused. See [Single sign-on](#single-sign-on). |
| `auth.oidc_required_amr` | `[]` | Authentication methods, `mfa` for example. When set, an ID token whose `amr` lists none of them is refused. |
| `auth.initial_password` | `refused` | `refused` or `allowed`. With `allowed`, an account can be created with a password chosen by its creator, for scripted set-ups and installations without mail. Its holder must replace that password at first login before doing anything else. |
| `auth.invite_hours` | `72` | How long the link that lets a new account's holder set their first password stays usable: from 1 to 168 hours. A system administrator may state another value in the same range. |
| `auth.reset_minutes` | `60` | How long a link that resets a password stays usable: from 5 to 720 minutes (12 hours). A system administrator may state another value in the same range. |
| `auth.password_login` | `everyone` | `everyone` or `break_glass`. With `break_glass`, only the accounts in `auth.break_glass_logins` log in with a password. |
| `auth.break_glass_logins` | `[]` | Login names of the system administrators who keep a password login when `auth.password_login` is `break_glass`. |
| `auth.mcp_oauth` | `True` | Whether MCP clients may obtain a token by OAuth. It takes effect only with `auth.transport: https`. See [MCP clients](#mcp-clients). |
| `auth.mcp_oauth_access_minutes` | `60` | Lifetime of an access token issued to an MCP client. At most 1440. |
| `auth.mcp_oauth_refresh_days` | `30` | Lifetime of the refresh token issued with it. At most 90. |
| `auth.mcp_oauth_dynamic_registration` | `True` | Whether an MCP client may register itself. With `False`, `/register` is not served, the metadata names no registration endpoint, and only clients that identify themselves by a client metadata document obtain a token. See [MCP clients](#mcp-clients). |
| `auth.mcp_oauth_redirect_hosts` | `[]` | The host names an MCP client may send the person's answer to, besides their own machine. Empty means any host over HTTPS. See [MCP clients](#mcp-clients). |

A value the backend cannot act on stops it at start with a message naming the setting. It is not
replaced by a default.

**Sessions.** One account may hold any number of sessions at a time, one per browser it logs in from.
The **Sessions** tab of the account page lists them and ends any one of them or all but the present one.
A system administrator can end every session of an account, and a password change ends them all.

### Wrong passwords

Wrong passwords are counted for an account and the client address they come
from. After `auth.login_failure_limit` in a row from one address, that address's logins to the account
are refused without the password being looked at, until `auth.login_lock_minutes` have passed since its
last one. Other addresses are still checked, so the account's holder signs in from their own while
another address is refused.

Wrong passwords for one account from many addresses are slowed. Once the addresses still counted have
given twice the limit between them, each address is allowed one wrong password per lock period. The
first password an address gives is always checked.

The account's holder is told at their next sign-in how many wrong passwords were tried and from which
address the latest came. System administrators are given a notice when the count for an account since
its last sign-in reaches the limit, and again each time it doubles. The count is by client address as
the backend observes it: behind a reverse proxy, state `auth.trusted_proxies`, or every login is counted
under the proxy's address.

### Breached passwords

`auth.breached_passwords` names a directory of range files of passwords exposed in breaches, in the
layout the Pwned Passwords downloader writes with one file per hash prefix: `<PREFIX>.txt` for each
five-character prefix of a SHA-1 hash, each line the rest of a hash and a count (`SUFFIX:COUNT`). A
password whose hash is listed there is refused wherever a password is set. The lookup reads the
directory only, so a deployment without outbound access can use it. A backend whose setting names a
directory with no range files in it does not start.

&nbsp;

## Outbound e-mail

The backend sends e-mail for one purpose: the link by which an account's holder sets their own
password. A deployment that states no `mail.host` sends none. The link is then shown once to the
administrator who asked for it, to pass on, and the login page offers no password reset.

| Setting | Default | Meaning |
| --- | --- | --- |
| `mail.host` | — | The mail server messages are handed to. Unset, the deployment sends no mail. |
| `mail.port` | by `mail.security` | The server's port. Unset, it is 587 for `starttls`, 465 for `tls` and 25 for `none`. |
| `mail.security` | `starttls` | `starttls`, `tls` (encrypted from the first byte) or `none`. The server's certificate is always verified. `none` is accepted only for a server on the loopback. |
| `mail.from` | — | Required with `mail.host`: the address messages are sent from. |
| `mail.username` | — | The user name the server asks for. Unset, the backend does not log in to it. |
| `mail.timeout_seconds` | `10` | How long one attempt to hand over a message may take. At most 30. |
| `mail.templates` | `{}` | The deployment's own wording of a message: `invitation`, `reset`, or both, each naming a file. See [below](#the-wording-of-the-messages). |

The server's password is not a setting. Put it in a file readable only by the backend's user and
name that file in the environment:

```bash
export ARCH_MAIL_PASSWORD_FILE=/run/secrets/mail-password
```

Each message is attempted once. When the server does not take it, the administrator who asked is
told why, and asking again sends a new link.

Anyone can ask for a reset on the login page by typing a login name or an e-mail address, and the
answer is the same whether or not an account was found. An account is sent such a reset at most once
in five minutes and five times a day. While a link an administrator issued is still usable, a request
sends nothing, so it cannot end that link.

### The wording of the messages

There are two messages: `invitation`, for a new account, and `reset`. Each has a built-in English
text. To word one yourself, write it to a file and name the file under `mail.templates`; a relative
path is read from the directory of the settings document.

```yaml
mail:
  host: smtp.example.org
  from: architecture@example.org
  templates:
    invitation: mail/invitation.txt
    reset: mail/reset.txt
```

A template is plain text. Its first line is the subject, the second is empty, and the body follows:

```text
Subject: Your architecture repository account

Hello {name},

an account with the login name {login} is ready for you at {deployment}.
Choose your password here:

{link}

The link works once and for {expires}.
```

The placeholders are these and no others:

| Placeholder | Stands for |
| --- | --- |
| `{login}` | the account's login name |
| `{name}` | the account holder's display name, or the login name where there is none |
| `{link}` | the link that sets the password |
| `{expires}` | how long the link works, in words ("72 hours") |
| `{deployment}` | the address of this deployment, as browsers reach it |

Write `{{` and `}}` for a brace that is meant as one. The body must contain `{link}` and the subject
must not: a subject is logged by the mail servers it passes. A template that breaks one of these
rules, names another placeholder, or cannot be read stops the backend at start with a message naming
the file and the placeholder.

**How a password is set.** No administrator sets another account's password. A system administrator
asks for a link for the account: an invitation for an account that has no password yet, a reset for
one that has. The link works once, for `auth.invite_hours` or `auth.reset_minutes`, and asking for a
new one ends the one before. A system administrator may state other validities in place of those
settings, in the same ranges, without a restart (`PUT /admin/api/access/password-link-validity`); a
value outside a range is refused, and a link already issued keeps its end. A setting outside its range
stops the backend at start. Using a link sets the password and ends every session and token of the
account. A reset can also end the account's sessions and its present password at the moment it is
asked for, for a password somebody else may know. Where the deployment sends mail, a person can ask
for a reset from the login page by login name or e-mail address; an account is sent at most one such
link in five minutes, and an address shared by several accounts, or that is another account's login
name, is sent none.

An account that was created by a login through the identity provider has no password here. It gets
no link and no reset and cannot log in with a password; the account list shows it as coming from the
provider.

With `auth.password_login: break_glass` there are no links. The break-glass administrators' passwords
are set on the host with `arch-identity`.

&nbsp;

## Which addresses reach the backend

Four settings decide this. They are independent, and each has a permissive default except the
bind address.

| Setting | Where | Default | Effect |
| --- | --- | --- | --- |
| Bind address | `arch-backend --host` | `127.0.0.1` | The interface the backend listens on. Another address needs `auth.mode: required`, or the explicit opt-in `--allow-remote-without-auth` (`backend.allow_remote_without_auth: true`). |
| Host names | `ARCH_ALLOWED_HOSTS` | loopback names | The `Host` values the backend answers to, comma-separated (`arch.example.org`, `10.20.20.34:*`). A request for another name is refused. |
| Client networks | `auth.client_networks` | no restriction | When set, requests from other addresses are refused, whatever credential they carry. The application's static files and `/health` stay reachable. |
| Trusted proxies | `auth.trusted_proxies` | none | Without one, the client address is the address of the connection. Behind a reverse proxy, name the proxy here so the address it reports is used instead. |

`auth.client_networks` is optional. A deployment whose firewall, VPN or reverse proxy already
limits who can connect leaves it unset.

`GET /api/access/me` answers the address the backend observes for the request. Use it to confirm
the client-network settings after a change: behind a proxy that is not declared, it shows the
proxy's address for every client.

&nbsp;

## Scenarios

**One person, one machine.** Nothing to configure: `auth.mode` is `none` and the backend listens
on the loopback address.

**An intranet without TLS, reached from an office network and a VPN.**

```yaml
auth:
  mode: required
  transport: http
  public_origin: http://arch.intranet.example:8000
  client_networks: ["10.20.0.0/16", "10.99.0.0/24"]   # office, VPN
```

with `ARCH_ALLOWED_HOSTS=arch.intranet.example:*`. Passwords, sessions and tokens cross that
network unencrypted. Use a host name that no other web application shares, and passwords that are
used nowhere else.

**Behind a TLS-terminating reverse proxy.**

```yaml
auth:
  mode: required
  transport: https
  public_origin: https://arch.example.org
  trusted_proxies: ["172.18.0.2"]
```

The proxy must set `X-Forwarded-For`. Moving an intranet deployment from HTTP to HTTPS changes
`auth.transport` and `auth.public_origin` and nothing else; people log in again.

&nbsp;

## Network postures

A deployment with accounts is reachable in one of three ways. In each, the content is never
public; only the sign-in is reachable. Every request for content needs a session or a token, and
without one the backend answers `401` in the same words for every address.

One deployment serves one organisation. Roles, groups and spaces divide access within it. They do
not isolate one organisation from another, and a deployment is not meant to be shared between
organisations.

**What answers before sign-in.** These addresses need no credential:

- the sign-in operations: the access state (`GET /api/access/me`), logging in, asking for a
  password reset, a password link, and single sign-on;
- under `auth.transport: https`, the MCP authorization server: `/authorize`, `/token`,
  `/register`, `/revoke` and the `/.well-known/` metadata documents;
- `/health`, which answers `{"status": "ok"}` and nothing more;
- the application's own files, which carry no repository content.

Before sign-in the access state names no engagement. The sign-in requests among these (logging in,
a password reset, setting a password with a link, single sign-on, `/authorize`, `/token` and
`/register`) are limited per client address and over all addresses together
([`limits:`](configuration.md#limits--request-rates-where-accounts-are-served)). Reading the access
state and the other addresses are not limited. Wrong passwords
slow the address they come from rather than lock the account ([Wrong passwords](#wrong-passwords)).

**Every refusal is logged.** A request refused before the application sees it leaves one line in
the backend's log, with the status, the reason and the client address:

```text
Refused: status=401 reason=session method=GET path='/api/entities' client=203.0.113.9
```

The reasons are `host` (421), `client_network`, `insufficient_scope` and the cross-site checks (403), `session` and
`token` (401), `request_too_large` (413), and the name of the limit (429). Keep the reverse proxy's
access log as well: it records what reached the proxy and never reached the backend.

### Intranet only

The deployment is reachable from the office network and nowhere else. The organisation's network
boundary is what stands in front of it.

- `auth.transport: https` where a certificate is available, `http` otherwise
  ([Scenarios](#scenarios)).
- `ARCH_ALLOWED_HOSTS` names the intranet host name.
- `auth.client_networks` is optional. Set it where other networks can route to the server.

### VPN or allow-listed addresses

The deployment is reachable from the VPN's address range, or from a list of addresses, and from
nowhere else.

- `auth.client_networks` lists the ranges. A request from any other address is refused with
  `403 client_network` before anything else is looked at, the sign-in operations and the MCP
  authorization server included. Only the application's files and `/health` stay reachable.
- Behind a reverse proxy, `auth.trusted_proxies` names the proxy, or every request appears to come
  from the proxy's address and the list admits everyone.
- Check the result from a client: `GET /api/access/me` answers the address the backend observes.

### Reachable from the internet

Anybody can reach the sign-in page. A reverse proxy terminates TLS in front of the backend, and the
backend is reachable only through it.

- `auth.transport: https` and an `https://` `auth.public_origin`. The backend then sends
  `Strict-Transport-Security`, and the session cookie is sent over HTTPS only.
- `auth.trusted_proxies` names the proxy, so the limits and the log see each client's own address.
- The backend's own port is not reachable from the network. With Docker Compose the `https` setup
  publishes it on the loopback only
  ([Moving to HTTPS](docker-compose.md#moving-to-https)).
- The proxy closes connections that are slow or idle. The backend sets no read timeout of its own
  and does not cap the number of connections. Give the proxy a header timeout, a request-body
  timeout, an idle timeout, a cap on connections per address, and a request rate limit per address
  in front of the backend's own limits.
- Prefer single sign-on with `auth.password_login: break_glass`. A password account has one factor;
  a second factor is the identity provider's, and `auth.oidc_required_amr` or `auth.oidc_required_acr`
  refuses a login that did not use it ([A second factor](#single-sign-on)). Restrict at the provider who may use the application:
  a first sign-in through the provider creates an account for anybody the provider admits.
- `auth.mcp_oauth: false` unless MCP clients connect by OAuth. Where they do,
  `auth.mcp_oauth_dynamic_registration: false` or `auth.mcp_oauth_redirect_hosts` narrows which
  clients can ask a signed-in person for approval ([MCP clients](#mcp-clients)).
- Outbound mail for password resets lets a holder recover an account on their own. An account is
  sent at most five resets a day ([Outbound e-mail](#outbound-e-mail)).

&nbsp;

## Roles, groups and spaces

An account reads and changes an engagement through a **role**: reader, writer or admin. A role is
given on the whole engagement or on a **space**, to an account or to a group of accounts.
A system administrator can give a role in every engagement: the same role in each engagement served,
including engagements attached later. It is an ordinary role and does not make its holder a system
administrator.

A group is a set of accounts that roles are given to; its members hold every role the group holds.
A group belongs to one place, the deployment or one engagement, and the administrators of that
place decide who is in it. A group is given a role outside its own place only by someone who
administers both places.

A system administrator can define further roles in the deployment's policy text: a policy template named
`role-<name>` that permits over `principal in ?principal` and `resource in ?resource`, for example
a reviewer who reads documents only:

```cedar
@id("role-reviewer")
permit(principal in ?principal, action in Action::"read", resource in ?resource)
when { resource is Collection && resource.kind == ArtifactKind::"document" };
```

Once the text is activated the role is given like the shipped ones. Removing a role from the text
leaves its holders with nothing from it; the preview of the change lists them.

A **space** is a named part of the deployment's content: content groups of one or more engagements
— model projects, diagram collections, document collections — or whole engagements. Spaces are kept
in the deployment's access data, not in any repository. A system administrator creates a space and says what
it holds, and a content group is in one space at most.

A role is given on a space in two ways. On the space itself it covers what the space holds in every
engagement. On a space's part of one engagement it covers that part only. Content in no space — a
group nobody has placed, and files in no group — is reached only through a role on the whole
engagement. A space that roles are given on cannot be renamed or removed until those roles are.

![Administration › Roles for one engagement: a row for each group and person, a column for the whole engagement and one for the space payments, and the role held in each cell, with a reader in every engagement marked as such](../media/administration-roles.png)

A role that writes on a space lets its holder create, edit and delete the entities, relations,
diagrams and documents that the space holds. Content outside the space is answered as content that
does not exist, in reads and in writes. Operations on the whole engagement need a role on the
engagement: saving and synchronising changes, importing a model, managing groups, and working with
candidate architectures. When an entity is renamed or deleted, the relations and diagrams that refer
to it are updated with it, including those in other spaces.

**Spaces restrict what the application shows and accepts. They are not a restriction on the
repository.** An engagement is one git repository, and anyone who can read that repository on the
git platform, or on the server's disk, reads all of it whatever role they hold here. Where two
groups of people must not see each other's content at all, keep that content in separate
engagements with separate repositories, or in separate deployments.

### The assurance store and clearance

No role above reaches the confidential assurance store, and being a system administrator does not
either. The store is read through a **clearance**: `clearance-green`, `clearance-amber`,
`clearance-amber-strict` or `clearance-red`, given in every engagement to an account or a group.
A clearance reads the store up to its level of the TLP 2.0 order (TLP:CLEAR, TLP:GREEN, TLP:AMBER,
TLP:AMBER+STRICT, TLP:RED; `TLP:WHITE` is accepted as the older name of TLP:CLEAR), and a reader is
shown nothing above it: a node, an analysis or an assurance diagram above the reader's clearance is
answered as one that does not exist, over the REST API, the MCP tools and the diagram viewer alike.
An account with no clearance is refused the store's content. It can still read
`GET /api/assurance/status`, which says whether the store is present and locked and whether the
caller is cleared, and nothing about what the store holds; the GUI then asks the reader to request
clearance and does not offer the assurance pages.

Writing the store takes the role `assurance-writer` as well, given in every engagement. Both
kinds of role are given in every engagement only; giving one on an engagement or a space is refused,
because which engagements' assurance work a holder reads comes from their ordinary roles there. A writer
cannot classify a record above their own clearance, and a record above it cannot be edited or deleted
by them.

A system administrator holds no clearance of their own, and may give themselves one, directly, through
a group they belong to, or by joining a group that holds one. That is recorded in the change history like
any other change, and every other system administrator is also told at their next login who cleared
themselves, to which level and when.

What a reader is shown is the lowest of three levels: their clearance, the deployment's
`storage.assurance.max_classification`, and, where accounts are served over plain HTTP, the
transport's cap.

The transport's cap is TLP:GREEN. Running over plain HTTP does not lift it. A system administrator
lifts it under **Administration › Assurance store**, which asks for a confirmation before raising
it, or by stating another level with `PUT /admin/api/access/assurance-transport`
(`{"level": "TLP:AMBER"}`), and goes back to TLP:GREEN with *Use the default* or by stating `null`. The statement is kept in
the access store with the account that made it and when, and `GET` on the same address answers both.
It holds from the next request. Each reader is still held to their clearance and to
`max_classification`.

![Administration › Assurance store: the level served over plain HTTP, here raised to TLP:RED, with Save and Use the default, and below it the items that record no engagement with the button that gives them to one](../media/administration-assurance-store.png)

Unlocking and locking the store are for system administrators only. A policy text that gives
another account a role over the store does not change that.

**One assurance store serves every engagement on the server, and keeps each engagement's work
apart.** Every analysis, node and edge records the engagement it was made in: the engagement whose
address the request came by. A reader is shown an item only when they are cleared for its level and
also read its engagement, so a clearance reads the assurance work of the engagements its holder reads
and no other. An edge joins items of one engagement, and an architecture reference is made from the
engagement of the item it belongs to; both are refused otherwise. An engagement that is detached takes
its items out of view until it is attached again.

The groups that file analyses record their engagement too. A group has no level of its own, so it is
listed to every reader of its engagement and to no one else; another engagement's group cannot be
deleted or filed into. An analysis is filed only into a group of its own engagement.

What is computed from the store is computed from what the reader may see. The STPA, CAST and GRC
completeness checks, the argument-completeness check and the GSN draft, over the REST API and the MCP
tools, report over the nodes and edges the reader is shown and name no other node. Their answer's
`visibility_limited` says whether that is less than was asked about: for one analysis, whether any of its
nodes was withheld; across the store, what the listings say, whether the reader is shown less than
TLP:RED. Neither form says what
or how much. A sealed baseline is listed only with the analysis it was sealed for; one sealed for no
analysis is treated as TLP:RED content of no engagement. A node is created only in an analysis its writer
may see.

Security records are kept apart the same way. A security-signal snapshot records the engagement it was
ingested in, and its components and vulnerability findings are read with it; a VEX assessment records its
own. Each engagement holds its own active snapshot of an element: an ingest supersedes only its own
engagement's active snapshot, so an element promoted to the enterprise and referenced by other engagements
can be assessed by each of them, and VEX revisions are numbered within each engagement. Another
engagement's snapshot is not shown and cannot be deleted. The lists of an element's components and
findings, the security statistics and a vulnerability's impact show the snapshots of every engagement the
reader reads, each labelled with its engagement (`engagement`); the security metrics are of the snapshot of
the engagement the request addressed (`basis_engagement`). A snapshot classified above the reader's
clearance is not shown either, and the metrics then answer `no_active_snapshot`. The metrics'
`visibility_limited`, and their `visibility_limited` content state, are the listings' ceiling notice: a
reader shown less than TLP:RED is never told `complete` or `no_findings`. An ingest's `request_id` is unique
per element across engagements, so a key another engagement used is refused without naming its snapshot.
The store keeps one identity for a vulnerability across engagements, merging its aliases, but a reader is
told whether a vulnerability is known, and by which identifiers, only from the findings they may read.

Items made before 0.13.0 record no engagement, and neither do groups, security snapshots and VEX
assessments recorded before then. On a server that serves one engagement, the store gives them that engagement when
it opens, and the assignment is kept: attaching a second engagement later leaves them with the first.
Attaching one also gives the first engagement anything made with no engagement since the store opened,
such as by a command-line tool. On a server that serves several, nothing is written: such records are
shown only to readers of every engagement served until a system administrator gives them to one, under
**Administration › Assurance store** or with `POST /api/assurance/assign-engagement`
(`{"engagement": "<name>", "dry_run": false}`). Only records with no engagement are changed, and only
those the administrator may read: an administrator is held to their own clearance and to the plain-HTTP
cap like anyone else. The act covers analyses, nodes, groups, security snapshots and VEX assessments; a
snapshot's components and vulnerability findings are read with its engagement. A group has no level, so
every group with no engagement is given it. The edges with no engagement between two items of that
engagement within view are given it in the same act. The answer says how many analyses and nodes, edges,
groups, snapshots and assessments were assigned and how many
unassigned records are above the administrator's view, without naming them; where none was within view
it says so. Without `"dry_run": false` nothing is written, and the answer says what would be assigned.

`GET /api/assurance/analyses?unassigned=true` and `GET /api/assurance/nodes?unassigned=true` list the
items that record none, as do `assurance_list_analyses` and `assurance_list_nodes` with
`unassigned: true`. A reader is shown only the items their clearance and the transport's cap allow.

### Reviewing proposed enterprise changes

An engagement proposes a change to promoted content by submitting it, which publishes a review branch on
the enterprise remote ([Proposing changes](../03-modeling/proposing-changes.md)). A deployment whose
enterprise repository is a clone of that remote lists those branches for review. Reading them takes the
role `enterprise-maintainer`, given in every engagement like a clearance; giving it on one engagement or
a space is refused. No reader, writer or admin role reaches the review, wherever it is given, and
running the backend with `--admin-mode` does not grant it.

Being a system administrator does not reach the review either, as it does not reach the assurance store.
A system administrator who reviews is given `enterprise-maintainer` like anyone else, and may give it to
themselves, directly, through a group they belong to, or by joining a group that holds it. That is
recorded in the change history, and every other system administrator is told at their next login who
gave themselves the role and when, in the same notice as a clearance someone gives themselves.

`GET /api/reviews` and the MCP tool `artifact_list_reviews` list the open review branches as the
deployment last fetched them. For each artifact a branch adds, changes or removes, they give its name and,
field by field, what `main` says beside what the branch would make it say. Reading one review,
accepting and rejecting take the same role; [Reviewing proposed changes](../03-modeling/reviewing-changes.md)
describes them.

A deployment that cannot carry a review out answers every review operation with `not_configured` (409
over REST, in band over MCP), naming the capability it lacks and how to provide it:

| `capability` | What is missing | Remedy |
| --- | --- | --- |
| `enterprise-mount` | No enterprise repository is served | Name its clone under `enterprise.local` in `arch-workspace.yaml`, or start the backend with `--enterprise-root` |
| `enterprise-clone` | The enterprise repository is not a git clone | Clone the enterprise remote at its configured location |
| `enterprise-remote` | The clone has no `origin` remote | Add the remote the engagements publish to as `origin` |

`GET /admin/api/server-info` gives the same answer as `review_capability_missing`, or `null` where reviews
can be carried out; the GUI offers **Reviews** from it, and names what is missing to a holder of the
role. A credential the remote asks for when a decision is pushed is asked for as any push asks for one
(`git_credentials_required`).

&nbsp;

## Attaching an engagement

A system administrator attaches an engagement to a running deployment and detaches it again, without a
restart. The repository comes from a git address (`https://` or `ssh://`), cloned with the
deployment's machine account into `engagements/<name>/architecture-repository` of the workspace, or
from a folder already inside the workspace's `engagements/` folder. Nothing outside that folder is
read.

Where an account reads several engagements, the navigation bar names the one the page is in and
opens a menu of the others; a system administrator also finds **Manage engagements** there.

![The engagement menu in the navigation bar, open on two engagements with the current one marked and Manage engagements at its foot](../media/engagement-switch.png)

Attaching is two steps. `POST /admin/api/engagements?check=true` looks at the repository and answers
its format against the format contract this product writes, what it carries, and a digest; a remote
repository is cloned for the check and removed again. `POST /admin/api/engagements` with that digest
attaches it, and only if it is still what was checked.

| Outcome | What happens |
| --- | --- |
| `current` | Attached. |
| `upgradable` | Attached read-only: served and searchable, written by nobody. The check names the `arch-repair upgrade` steps it needs. |
| `findings` | Attached, with what it carries left inert: access files in `.arch-repo/access/` grant nothing, and git configuration or hooks that name a program are never run. |
| `refused` | Not attached: a repository that is not an architecture repository, one written by a newer product, one that links outside itself, or one beyond the size limits. |

A repository that needs an upgrade and is too old even to open, such as one whose `groups.yaml` names
a meta-ontology this product no longer reads, is attached pending its upgrade: it is not opened,
indexed or served at its address until its upgrade is accepted, and the engagements list says so. A
repository that needs no upgrade and still cannot be opened is refused with the reason; the deployment
serves on.

An engagement attached read-only is upgraded from its page. `GET /admin/api/engagements/<name>/upgrade`
runs the upgrade steps on a copy and shows each file they would change; nothing is written.
`POST` with `{"decision": "accept", "expected_digest": …}` applies them as one commit by the
deployment's machine account, with `Requested-by:` naming the administrator and `Upgraded-from:`
naming the earlier format, and pushes it. Where the remote refuses a push to the branch, the commit is
pushed to `arch-upgrade/format-<N>` instead and the engagement stays read-only until that branch is
merged upstream; accepting again after that opens it for writing. `"reject"` leaves it read-only.
Attaching, detaching and each decision appear in the access change history.

Every git process runs with `core.fsmonitor=false` and `core.hooksPath=/dev/null`, and a clone also
with git's file and `ext` transports refused and without submodules.

An attached engagement is served at every start until it is detached. Detaching
(`DELETE /admin/api/engagements/<name>?confirm=<name>`, previewed with `preview=true`) stops serving it
and leaves its repository where it is. The roles, groups and tokens that name it stay in the access
store and grant nothing while it is not served. An engagement the start configuration serves
(`arch-backend --engagement`, or the workspace's active one) is not detached this way.

&nbsp;

## Single sign-on

A deployment with accounts can let people log in through an OpenID Connect provider, such as
Keycloak, Microsoft Entra ID or Okta. The provider establishes who someone is. What they may do is
decided here, by roles and groups of this deployment.

**At the provider**, register this deployment as a web application (authorization code flow with
PKCE) with the redirect URI

```
<auth.public_origin>/api/access/sso/callback
```

**Here**, state the provider and the client id, and give the client secret as a file:

```yaml
auth:
  mode: required
  transport: https
  public_origin: https://arch.example.org
  oidc_issuer: https://login.example.org/realms/main
  oidc_client_id: architectonic
  oidc_label: Example ID
  oidc_group_mapping:
    architects: modellers          # group at the provider: local group
```

```bash
export ARCH_OIDC_CLIENT_SECRET_FILE=/run/secrets/oidc-client-secret
```

A client registered without a secret (a public client) needs no file. The secret itself in an
environment variable is refused, as for the pepper.

**Accounts.** The first login of a person creates a local account for them, without a password and
without any role. It is linked to the provider's subject identifier, so a changed name or e-mail
address at the provider is the same account. A provider user whose name equals an existing local
account's does not become that account; they get one of their own, named `<name>@<provider host>`.

**Groups.** `auth.oidc_groups_claim` names the claim of the ID token that lists a person's groups
at the provider, and `auth.oidc_group_mapping` names the local group each one corresponds to.
Create the local groups and give them their roles here. At every login the memberships that came
from the provider are set to what the claim lists now; memberships an administrator made here are
left as they are. A local group that makes its members system administrators is entered through the
provider only with `auth.oidc_may_grant_system_administration: true`.

**Keeping a password login.** Set `auth.password_login: break_glass` and name at least one system
administrator in `auth.break_glass_logins`. Those accounts keep logging in with their password, including
while the provider is unreachable; everyone else uses the provider.

**A second factor.** A password account here has one factor. Where people are to sign in with a
second one, have the provider require it, and state how its ID token reports it:
`auth.oidc_required_amr: [mfa]` where the provider lists the methods used in `amr`, or
`auth.oidc_required_acr` with the context class the provider names its multi-factor sign-in by. A
login whose ID token does not show it is refused, and the backend's log says which claim was missing.
What a provider puts in these claims differs between providers; check one login's ID token before
relying on it.

**Sessions after single sign-on.** A login through the provider starts a session of this deployment,
under the same idle and absolute limits as a password login. The provider's own session neither
extends nor ends it. Logging out here does not log the person out at the provider, and logging out
at the provider leaves this session running until it ends here. To end someone's access at once,
disable the account here or end its sessions.

**Clocks.** An ID token is valid for a few minutes. `auth.oidc_leeway_seconds` (120 at most) is the
clock difference tolerated. `GET /admin/api/access/sso` shows a system administrator the provider in use and
how far this server's clock is from the provider's.

**Over plain HTTP.** Many providers accept an `http://` redirect URI only for `localhost`. On an
intranet deployment without TLS, single sign-on works where the provider accepts the deployment's
`http://` address; local accounts work everywhere.

&nbsp;

## MCP clients

An MCP client connects to one of four addresses of a deployment:

| Address | For | Scopes it needs |
| --- | --- | --- |
| `/mcp/read` | reading the architecture repository | `arch:read` |
| `/mcp/write` | changing it | `arch:read`, `arch:write` |
| `/mcp/assurance-read` | reading the assurance store | `arch:read`, `arch:assurance` |
| `/mcp/assurance-write` | changing it | `arch:read`, `arch:write`, `arch:assurance` |

A client presents either a personal access token or a token it obtained by OAuth.

**Personal access tokens** work on every deployment with accounts, over HTTP and HTTPS. A person
makes one on the **Access tokens** page, which also shows the client configuration to paste.
A token may also name spaces. It then reaches only what those spaces hold of
its engagements, and the enterprise baseline. Content in no space, the engagement's configuration
and its candidate architectures are outside it, even where its owner reads them.

![The New token form on the Access tokens page: the engagements the token reaches, the group Only these spaces with payments chosen and storefront left, and the line above Make token restating the reach](../media/account-access-token-spaces.png)

**OAuth** is available where the deployment is served over HTTPS (`auth.transport: https`). A client
that supports MCP authorization needs only the address: it is told where to obtain a token, opens
the browser, and the person logs in here — with a password or through single sign-on — and is shown
which client asks, where its answer is sent, which address it would use and what it could do there.
The token the client receives

- acts for that person and reaches nothing they cannot reach themselves;
- never administers the deployment, whatever the person may do;
- is valid at the one address it was issued for;
- lasts `auth.mcp_oauth_access_minutes`, and is renewed with a refresh token that is replaced at
  every use. A refresh token used twice ends the client's access.

Disabling an account ends the tokens clients hold for it. Over plain HTTP none of the OAuth
addresses is served, and MCP clients use personal access tokens.

Clients identify themselves by a client metadata document (an `https://` address the deployment
fetches) or register themselves dynamically. The deployment fetches such a document over HTTPS from
public addresses only. A deployment whose egress is restricted must allow that request for the
clients it expects, or those clients register dynamically.

A client registers itself without signing in, and names itself and its redirect address as it likes.
A client registered as a well-known agent, with a redirect address of its own, can then ask a signed-in
person to approve it; the consent page shows where the answer goes, and approving hands that client a
token for the person's reach. Two settings narrow this:

- `auth.mcp_oauth_dynamic_registration: false` stops registration. Clients that identify themselves by a
  client metadata document still connect, because the document is fetched from the client's own
  address.
- `auth.mcp_oauth_redirect_hosts` lists the hosts an answer may go to. The person's own machine
  (`localhost` and the loopback addresses) is always allowed, which is where desktop and command-line
  clients receive it. The list applies to registered clients and to clients with a metadata document.

A deployment that has no MCP clients connecting by OAuth sets `auth.mcp_oauth: false`.

&nbsp;

## Commits and who made them

With accounts, a change is committed by the backend on behalf of the account that asked for it.

| Part of the commit | Value |
| --- | --- |
| Author | The account: its display name and e-mail address. An account without an address gets one made from its id and the deployment's host name. |
| Committer | The service identity, from `ARCH_GIT_AUTHOR_NAME` and `ARCH_GIT_AUTHOR_EMAIL`. |
| Trailer | `Requested-by: <login>`, and for a change made with a token `Requested-by: <login> via token "<token name>"`. |
| Trailers of a save | `Changed-by: <login> — <n> writes`, one for each account whose changes the save commits. `Maintained-for: <login> (<operation>) — <n> files` for each change that also updated other content to keep the model consistent, such as the diagrams and relations that named a deleted entity. Where a deletion left a diagram referring to the deleted entity, the line ends `, 1 diagram left referring to it`. |

A change is written to the working tree and committed by a save, and the save's author is the account
that saved. The `Changed-by:` and `Maintained-for:` trailers name every account whose changes it
commits. They give counts and never name a file, because content maintained for a change can lie in a
space that some readers of the history cannot see. `git log -- <file>` finds the commit of a given
file. A change discarded before the save is not named.

The backend can sign its commits. Set `ARCH_GIT_SIGNING_KEY_FILE` to the path of an SSH private key
without a passphrase, readable by the backend's user:

```bash
ssh-keygen -t ed25519 -N "" -C "architecture repository service" -f secrets/commit-signing
```

Every commit the backend makes then carries an SSH signature by that key. The signature states that
the commit was made through this backend; the author line states for whom. Publish the public key
(`secrets/commit-signing.pub`) where reviewers verify signatures, for example as a signing key of
the service account on the git platform. When the variable names a file that cannot be read, the
backend commits nothing and the refusal names the variable. Unset, commits are not signed by the
backend and git's own configuration applies.

&nbsp;

## The export stamp on a portable file

A [portable diagram file](../03-modeling/diagramming.md#exporting-a-diagram-as-a-portable-file) leaves
the product, so it says where it came from. Its foot reads:

```text
Exported by Ada Lovelace, 2026-12-09T10:00:00Z from ENG-ARCH-REPO, version 0.14.0.
```

The time is UTC. The repository is named as the deployment serves it, and the version is the product's.
The file's metadata states the same values as `architectonic:exported-at`, `architectonic:exported-from`,
`architectonic:product-version` and `architectonic:exported-by`, and adds
`architectonic:decision-log-entry`: the id of the decision-log entry that records the export. A system
administrator finds that entry under the same id in the decision log.

The exporter is named by the display name of their account only, never by login, e-mail address or account
id. An account without a display name is not named. To leave exporters' names out of every file, set:

```yaml
exchange:
  portable_file_names_exporter: false
```

The export is still recorded in the decision log by account. A single-user installation names nobody in
the file, and since it keeps no decision log, the file names no entry.

&nbsp;

## Command-line tools and the stdio bridges

The stdio MCP bridges, `arch-write-cli` and `arch-repair` reach the backend over HTTP. Against a
backend with accounts they need a personal access token of the person running them:

```bash
export ARCH_TOKEN_FILE=~/.config/architectonic/token     # a file holding the token, mode 0600
```

`ARCH_TOKEN` takes the token itself and is the less safe form, because a process's environment is
readable by its child processes. The token is sent to the configured backend only and is not
repeated when that backend redirects elsewhere. Make the token on the **Access tokens** page; a tool
that writes needs one made with write access.

&nbsp;

## Backup and restore

Back up the identity store's directory, the revocation journal and the pepper file. The journal
belongs on a different volume than the store.

The directory holds three databases: the identity store (`identity.sqlite3`), the decision log
(`access-decisions.sqlite3`) and the policy sets with their activations (`access-policies.sqlite3`).
The first two use a write-ahead log, kept in files of the same name ending in `-wal` and `-shm`, so
a copy of the database files alone misses their newest writes. Take the copy with

```bash
arch-identity backup --to <empty directory>
```

which writes each database as one complete file while the backend keeps running. A plain file copy
is complete only when it includes the `-wal` files or is taken with the backend stopped. Restoring
the directory brings back the policy set that was in force when the backup was taken, with the
record of who activated it.

An identity store is restored with one command, after its backup file is put in place:

```bash
arch-identity restore
```

It applies every revocation recorded since the backup and ends every session and token, so people
log in again and make new tokens. A backend does not start over a store that was copied back
without this command; its message names the command.

`arch-identity status` shows whether the store and the journal are in step.

Restore the journal from a backup only when the journal itself was lost. One that survived holds the
revocations made after the backup, which an older copy would undo. In a Docker deployment,
`docker/backup-volumes.sh` takes and restores all of this; see
[Volumes and backup](docker-compose.md#volumes-and-backup).

&nbsp;

---

*See also: [Configuration](configuration.md) · [CLI & backend](cli-and-backend.md) · [Docker Compose deployment](docker-compose.md)*

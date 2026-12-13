# Docker Compose Deployment

Run the whole stack — GUI, REST API, and all MCP endpoints — as a single
container, with optional profiles for HTTPS through Caddy and alternative
assurance storage. Everything starts **non-interactively**: git and assurance
credentials come from mounted secret files, never from a prompt.

- [Quick start](#quick-start)
- [What runs](#what-runs)
- [Configuration model](#configuration-model)
- [Profiles](#profiles)
- [Secrets are files](#secrets-are-files)
- [Assurance storage matrix](#assurance-storage-matrix)
- [Intranet access and HTTPS](#intranet-access-and-https)
- [Whom one deployment serves](#whom-one-deployment-serves)
- [Resource limits](#resource-limits)
- [Volumes and backup](#volumes-and-backup)
- [Connecting MCP clients](#connecting-mcp-clients)
- [Operations](#operations)
- [Logs and retention](#logs-and-retention)

&nbsp;

## Quick start

```bash
cp .env.example .env                 # set ARCH_ALLOWED_HOSTS and ARCH_PUBLIC_ORIGIN
$EDITOR arch-workspace.server.yaml   # point at your git repos
install -d -m 0700 secrets           # one file per secret, see below
printf '%s\n' '<personal-access-token>' > secrets/git-token
head -c 48 /dev/urandom | base64 > secrets/identity-pepper
sudo chown -R 10001:10001 secrets && sudo chmod 0400 secrets/*
docker compose up -d --build         # GUI + MCP on :8000, plain HTTP, accounts, assurance OFF
docker compose exec app arch-identity init-administrator --login <name>
```

Open `http://<intranet-host>:8000` and log in as that administrator; `curl
http://<intranet-host>:8000/health` checks the backend. That default stack is a complete
**no-assurance** deployment with accounts, for an intranet reached through a VPN or from the
office network. [Intranet access and HTTPS](#intranet-access-and-https) covers what guards it,
what plain HTTP leaves exposed, and the move to HTTPS.

&nbsp;

## Just want to look at it?

```bash
docker compose -f docker-compose.demo.yml up -d --build
```

No `.env`, no workspace file to edit, no credentials: the demo runs the bundled
self-describing model against the public demo enterprise repository, imports
authoring guidance, and creates, unlocks and seeds the assurance store. Tear it
down with `docker compose -f docker-compose.demo.yml down -v`.

It is a **standalone** file, not an overlay on the one above — its own project
name, image tag (`architectonic:demo`) and volume set. Nothing it does touches a
`docker-compose.yml` you have configured, the two can run at once
(`ARCH_DEMO_PORT=8100`), and a `down -v` on the demo cannot reach a real store.
The demo publishes its port on this machine's loopback only, and runs with the same
read-only hardening as the deployment. To show it to others on the LAN, publish it on
every interface with `ARCH_DEMO_BIND=0.0.0.0`; anyone who reaches the port can then
read and change the demo, since it has no sign-in.
The bundled model is mounted read-only and copied into the demo's `demo-data`
volume on first start: authoring edits that copy, never your clone. It survives
`down`; `down -v` deletes the volume together with any demo authoring.

Everything the demo turns on is a default that an explicit variable still beats,
so `ARCH_ENABLE_ASSURANCE=false` gives a demo without the assurance side. The
switch behind it is `ARCH_DEMO`, which the entrypoint reads to default
`ARCH_ENABLE_ASSURANCE`, `ARCH_IMPORT_GUIDANCE` and `ARCH_SEED_ASSURANCE` —
usable in your own compose file too, though a real deployment wants the seed off
(it is confined to a store the same run created, precisely so a restart cannot
replace authored content).

&nbsp;

## What runs

A single `app` container runs the unified backend, which serves every interface
on one port (`8000`):

| Path | Interface |
|---|---|
| `/` | GUI (pre-built Vue SPA) |
| `/api/*` | REST API |
| `/api/events` | Server-Sent Events stream |
| `/mcp/read`, `/mcp/write` | Architecture MCP (query / authoring) |
| `/mcp/assurance-read`, `/mcp/assurance-write` | Assurance MCP (gated; locked unless enabled) |

The image is multi-stage: a Node stage builds the SPA, a `uv` stage resolves
Python dependencies, fetches the pinned `plantuml.jar` and builds Graphviz from its
pinned release source (`get-diagram-runtime`), and cuts a Java runtime down to the
modules PlantUML uses (`jlink`); a slim runtime stage carries that Java, that Graphviz,
and the fonts the diagram renderer needs. Building the image therefore
reaches `gitlab.com` for the Graphviz source, besides the Python, npm and Maven
registries, and compiles it, which adds a few minutes to a build.

The container runs as the unprivileged user `arch` (uid 10001), with a read-only root
filesystem, no Linux capabilities and `no-new-privileges`. It writes only to its
[volumes](#volumes-and-backup) and to two `tmpfs` mounts: `/tmp`, for PlantUML and git
scratch files, and `/run/arch`, which holds the live settings document. The image's own
code is owned by root, so the process serving it cannot change it. Docker probes
`/health` from inside the container every 15 seconds.

&nbsp;

## Configuration model

Four layers, each with a clear job:

| Layer | File | Holds |
|---|---|---|
| **Toggles** | `.env` (from `.env.example`) | profile selection, host names, ports, accounts (mode, transport, public origin), backend selection, file names of the secrets |
| **Secrets** | `./secrets/` (mounted read-only at `/run/secrets`) | git token, SSH deploy key, assurance master password, identity pepper, single sign-on client secret, commit-signing key |
| **Repositories** | `arch-workspace.server.yaml` (mounted read-only) | which git repos to clone & sync |
| **Backend settings** | `config/settings.server.yaml` (baked into the image) | port, diagrams, TLP ceiling, storage defaults |

The image carries `config/settings.server.yaml` as `/app/config/settings.yaml`, a
template. On every start the entrypoint copies it to `/run/arch/settings.yaml`
(`ARCH_SETTINGS_PATH`), applies the `.env` toggles there (the `auth` mode, transport, public
origin, trusted proxies and client networks; assurance on or off, its storage backends,
`ARCH_MAX_CLASSIFICATION`, `ARCH_SEMANTIC_SEARCH`), and the backend and every
`docker compose exec app arch-…` command read that copy. Nothing written to it survives a
restart, so `.env` stays authoritative. To replace the template, mount your own file
read-only over it: uncomment the settings mount in `docker-compose.yml`.

&nbsp;

## Profiles

Profiles add optional services. Combine them on the command line, or set
`COMPOSE_PROFILES` in `.env` to make a set sticky.

| Profile | Adds | Use when |
|---|---|---|
| *(none)* | `app` only | the intranet setup: GUI + MCP over plain HTTP with accounts, **no assurance** — the default |
| `https` | Caddy terminating TLS in front of the app | serving GUI + MCP over HTTPS ([below](#moving-to-https)) |
| `pocketbase` | PocketBase service as the assurance store | a shared, multi-workstation assurance store |

```bash
docker compose up -d                              # default: intranet, plain HTTP
docker compose --profile https up -d              # + HTTPS through Caddy
docker compose --profile pocketbase up -d         # + PocketBase store backend
COMPOSE_PROFILES=https docker compose up -d       # equivalent, via .env
```

`proxy`, the profile's earlier name, still selects Caddy.

Assurance itself is a toggle, not a service, so it is controlled in `.env`
(`ARCH_ENABLE_ASSURANCE`) rather than by a profile — see below. The default
(`false`) is the no-assurance deployment.

&nbsp;

## Secrets are files

Every secret is a file in `./secrets`, which compose mounts read-only at
`/run/secrets`, and `.env` names the file with a variable ending in `_FILE`. The
product reads the file itself, so the secret is not in the container's environment,
where `docker inspect` and `/proc/1/environ` would show it to anyone with Docker or host
access, and not in an image layer. The container has no TTY, so the prompts that would
otherwise appear are skipped by design.

| Secret | File (suggested) | Named in `.env` by |
|---|---|---|
| Git personal access token (HTTPS remotes) | `secrets/git-token` | `ARCH_GIT_HTTPS_TOKEN_FILE=/run/secrets/git-token` |
| Git password for an explicit `ARCH_GIT_HTTPS_USERNAME` | `secrets/git-password` | `ARCH_GIT_HTTPS_PASSWORD_FILE=/run/secrets/git-password` |
| SSH deploy key (SSH remotes) | `secrets/id_ed25519` | `ARCH_GIT_SSH_KEY=/run/secrets/id_ed25519` |
| SSH key passphrase, if it has one | `secrets/ssh-key-passphrase` | `ARCH_GIT_SSH_PASSWORD_FILE=/run/secrets/ssh-key-passphrase` |
| Assurance master password | `secrets/assurance-master-password` | `ARCH_ASSURANCE_MASTER_PASSWORD_FILE=/run/secrets/assurance-master-password` |
| Identity pepper, with accounts (`auth.mode: required`) | `secrets/identity-pepper` | `ARCH_IDENTITY_PEPPER_FILE=/run/secrets/identity-pepper` |
| Client secret for single sign-on | `secrets/oidc-client-secret` | `ARCH_OIDC_CLIENT_SECRET_FILE=/run/secrets/oidc-client-secret` |
| SSH key that signs the backend's commits | `secrets/commit-signing` | `ARCH_GIT_SIGNING_KEY_FILE=/run/secrets/commit-signing` |

The container runs as uid 10001, so the files must be readable by it:

```bash
install -d -m 0700 secrets
printf '%s\n' '<personal-access-token>' > secrets/git-token
openssl rand -base64 32 > secrets/assurance-master-password    # only with assurance on
head -c 48 /dev/urandom | base64 > secrets/identity-pepper     # only with accounts
sudo chown -R 10001:10001 secrets && sudo chmod 0400 secrets/*
```

**The identity pepper** keys the stored hashes of sessions and personal access tokens. A backend
with `auth.mode: required` does not start without it, so create it before the first start with
accounts, and keep it for the life of the deployment: replacing it ends every session and token.
It lives in `./secrets`, apart from the `arch-identity` volume, so a copy of the identity store
alone yields no usable credential. [The identity pepper](access-configuration.md#the-identity-pepper)
says what it is and what losing it means; the client secret and the signing key are described under
[Single sign-on](access-configuration.md#single-sign-on) and
[Commits and who made them](access-configuration.md#commits-and-who-made-them).

A variable that names a file the container cannot read, or an empty one, stops the start
with a message naming the variable, rather than letting the backend run as though no
secret were configured. Leave a variable empty when the deployment does not need that
secret, for example `ARCH_GIT_HTTPS_TOKEN_FILE=` for SSH remotes or a public repository.
`ARCH_SECRETS_DIR` moves the host directory.

The variables without `_FILE` (`ARCH_GIT_HTTPS_TOKEN`, `ARCH_GIT_HTTPS_PASSWORD`,
`ARCH_GIT_SSH_PASSWORD`, `ARCH_ASSURANCE_MASTER_PASSWORD`) still work and win over the file
forms, but put the secret in the environment; the entrypoint logs a warning for each one
set. The pepper and the client secret have no such form: the backend refuses `ARCH_IDENTITY_PEPPER`
and `ARCH_OIDC_CLIENT_SECRET` in its environment.

**SSH remotes.** With the key at `secrets/id_ed25519` and `ARCH_GIT_SSH_KEY` naming it,
the entrypoint builds the ssh command around that key with
`StrictHostKeyChecking=accept-new` and `BatchMode=yes`: the first pins the host key on
first contact and still refuses a *changed* one, without which a container with an empty
`known_hosts` fails with "Host key verification failed"; the second makes ssh fail rather
than wait on a prompt no container can answer. The pinned host keys live in the
`arch-home` volume.

`ARCH_GIT_SSH_COMMAND` takes a full ssh command for a setup those flags do not fit,
and wins when set.

If the SSH port is blocked outright — the probe *times out* rather than failing —
prefer an HTTPS remote with a token, which corporate networks usually allow.

**Assurance** — when enabled with the SQLCipher store, the encryption key is
managed in a headless Fernet vault keyed by the master password:

```ini
ARCH_ENABLE_ASSURANCE=true
ARCH_ASSURANCE_MASTER_PASSWORD_FILE=/run/secrets/assurance-master-password
```

On first boot the entrypoint creates the store and sets its activation gate. The vault
(`$HOME/.config/arch-assurance`) and the store (`/app/.arch-assurance`) live in named volumes, so
every later start finds both already there. Keep a copy of the master password apart from the
backups, and save the recovery key offline once:

```bash
docker compose exec app arch-assurance export-key
```

### Why a container sets `activation_policy: persistent`

Whether a *newly started* process opens the store by itself is a deployment choice, and the shipped
default is `manual`: a new process starts locked and `unlock` authorizes the process that is running.
That is the right default for a workstation, where a restart is already a human act and walk-up access
to an unattended session is the threat.

A container is the opposite case. The process that serves assurance is `arch-backend`, started at the
very end of the entrypoint — and nobody is inside the container to authorize it. Under `manual` the
store would therefore be locked after every `docker compose up` and every restart, no matter how many
times the entrypoint ran `unlock`: that command sets the gate and authorizes *a* running backend, and
at that point in the script the backend does not exist yet.

So the entrypoint asserts `persistent`, which is the policy this deployment shape exists for — the
backend opens the store from the gate on start, until `arch-assurance lock` revokes it. Override
deliberately if you want the ceremony:

```ini
ARCH_ASSURANCE_ACTIVATION_POLICY=manual     # persistent (container default) | manual
```

Under `manual`, assurance stays unavailable until you run it yourself, and the entrypoint says so on
start rather than leaving you to discover it:

```bash
docker compose exec app arch-assurance unlock
```

**What `persistent` does and does not concede.** It removes the per-restart ceremony, not the
protection: the store still opens only because the gate is set and the key is readable, and
`arch-assurance lock` still revokes access immediately on the running backend. In this deployment the
real secret is the master password in its secret file — the entrypoint refuses to start without
it — so a gate requiring a second manual step on top of it adds ceremony rather than security. As
everywhere else, this bounds application-level access and not extraction of the key by something
that can already read that file.

&nbsp;

## Assurance storage matrix

Enabled only when `ARCH_ENABLE_ASSURANCE=true`. Selected in `.env`; the
entrypoint applies the choice on start.

```ini
ARCH_ASSURANCE_STORE_BACKEND=sqlcipher          # sqlcipher | private-git | pocketbase
ARCH_ASSURANCE_SIGNALS_BACKEND=sqlcipher-colocated
ARCH_ASSURANCE_ARCHIVE_BACKEND=standard         # standard | worm | s3-worm | azure-blob-worm
ARCH_ASSURANCE_ACTIVATION_POLICY=persistent     # persistent (container default) | manual
ARCH_MAX_CLASSIFICATION=TLP:AMBER               # exposure ceiling over REST/MCP
```

- **`sqlcipher`** (default) — one encrypted file in the `arch-assurance` volume; init and
  activation are automatic as above, and the backend opens it on start under the `persistent`
  policy the entrypoint asserts.
- **`private-git`** / **`pocketbase`** — supported, but need a one-time bootstrap.
  For PocketBase, run the `pocketbase` profile, set
  `ARCH_POCKETBASE_URL=http://pocketbase:8090` plus admin credentials, then once:
  ```bash
  docker compose exec app arch-assurance pocketbase-init \
    --base-url http://pocketbase:8090 --admin-token <token>
  ```
- **Cloud WORM archives** need no extra service, only env:
  ```ini
  ARCH_ASSURANCE_ARCHIVE_BACKEND=s3-worm
  ARCH_S3_BUCKET=my-worm-bucket        # Object Lock enabled at creation
  ARCH_S3_OBJECT_LOCK_MODE=GOVERNANCE
  AWS_ACCESS_KEY_ID=...
  AWS_SECRET_ACCESS_KEY=...
  ```
  The `cloud-archive` SDKs (boto3 + Azure) are in the image by default. For a
  leaner image without them, build with `--build-arg ARCH_PIP_EXTRAS=""`.

Full backend semantics: [Assurance storage & confidentiality](../04-assurance/storage-and-confidentiality.md).

&nbsp;

## Semantic search

Set `ARCH_SEMANTIC_SEARCH=true` in `.env` to have search also retrieve by meaning, fused with
keyword search. The embedding model it needs (about 31 MB) is not part of the image. The first start
with the switch on downloads it into the `arch-models` volume; every later start, and every rebuilt
image, reads it from there and downloads nothing. If the download fails, the container still starts
and search answers by keyword alone; the backend log says why.

Leaving the variable unset keeps whatever `storage.read_model.semantic_search` says in the settings
document, which is off unless you mounted one that turns it on. The demo turns it on. What the setting
does is described in [Configuration](configuration.md#configsettingsyaml--backend).

&nbsp;

## Intranet access and HTTPS

### The intranet setup

The default stack serves plain HTTP on port 8000 to an intranet: clients reach it
through the company VPN or from the office network, by a host name of its own (for
example `arch.intranet.example`), which the intranet DNS resolves to the Docker host.

**Accounts.** Every request needs a session or a personal access token. `.env` states the
mode, the transport and the address browsers use, and the entrypoint writes them into the
live settings document:

```ini
ARCH_AUTH_MODE=required          # the default
ARCH_AUTH_TRANSPORT=http
ARCH_PUBLIC_ORIGIN=http://arch.intranet.example:8000
ARCH_IDENTITY_PEPPER_FILE=/run/secrets/identity-pepper
# ARCH_CLIENT_NETWORKS=10.20.0.0/16,10.99.0.0/24   # optional: office and VPN ranges
```

Because the backend authenticates every request, it may listen on all of the container's
interfaces. With accounts on, the start stops with a message naming `ARCH_PUBLIC_ORIGIN` when it
is not set. The first system administrator is created inside the container, once:

```bash
docker compose exec app arch-identity init-administrator --login <name>
```

Everything else about accounts (roles, groups, tokens, single sign-on) is described in
[Accounts and Access: Configuration](access-configuration.md).

**Without accounts.** A deployment that served its intranet before accounts existed, on a network
that guards the address itself, can keep doing so. Set both lines in `.env`:

```ini
ARCH_AUTH_MODE=none
ARCH_ALLOW_REMOTE_WITHOUT_AUTH=true
```

Every request is then served without sign-in to anyone who can reach the address, and
`ARCH_PUBLIC_ORIGIN` is not needed. Either line alone leaves the backend refusing to serve
beyond the container's loopback.

**A host name of its own.** Give the deployment a host name that no other web application
uses. A browser keeps the session cookie per host name, whatever the port, so another
application served under the same name could read it. `ARCH_ALLOWED_HOSTS` in `.env` is required, and compose refuses
to start without it. Set it to that host name, with any port:

```ini
ARCH_ALLOWED_HOSTS=arch.intranet.example:*
```

The backend answers only to those names and the loopback names, and refuses any other
`Host` with `421` on the GUI, REST and MCP alike, so a web page cannot reach it by
pointing a domain of its own at the address. Add an IP address (`10.0.0.5:*`) only if
clients use it. `*` turns the check off.

**An intranet without a DNS name.** Where the deployment cannot be given a host name, it may be
addressed by the Docker host's IPv4 address:

```ini
ARCH_PUBLIC_ORIGIN=http://10.20.30.40:8000
ARCH_ALLOWED_HOSTS=10.20.30.40:*
```

That address must then serve no other web application on any port, because a browser scopes
cookies to the host and not to the port. Everyone uses that one address: a session started
there is not sent to the same machine under another name.

**What plain HTTP leaves exposed.** Over HTTP, passwords, session cookies, personal access
tokens and the repositories' content cross the network unencrypted. Anyone who can read the
traffic between a client and the Docker host can read them and act as the person who sent
them. A deployment that runs on plain HTTP accepts that risk, and should record the
acceptance where it keeps its other risk decisions. It is reasonable only where the network
itself is restricted to the people the deployment serves, as an office network and a VPN
are. The product states the exposure and limits it:

- the login page says that the connection is not encrypted and that the password must not be
  one used anywhere else, and every page shows the transport;
- the confidential assurance store serves nothing above TLP:GREEN over plain HTTP, whatever a
  reader's clearance, until a system administrator lifts that cap
  ([The assurance store and clearance](access-configuration.md#the-assurance-store-and-clearance));
- MCP clients connect with personal access tokens, which a person can revoke at once and which
  end by themselves after their lifetime.

Move to HTTPS as soon as a certificate is available.

### Moving to HTTPS

The `https` profile puts Caddy in front of the app. Caddy terminates TLS on port 443,
redirects port 80 to it, and forwards GUI, REST, the event stream and MCP to the app,
streaming preserved. `docker/Caddyfile` is the reference configuration.

```ini
COMPOSE_PROFILES=https
ARCH_SITE_ADDRESS=https://arch.intranet.example
ARCH_ALLOWED_HOSTS=arch.intranet.example:*
ARCH_AUTH_TRANSPORT=https
ARCH_PUBLIC_ORIGIN=https://arch.intranet.example
ARCH_CADDY_TLS=internal
```

```bash
docker compose up -d
```

1. **Choose the certificate.** Two sources suit an intranet:
   - *A certificate from the corporate PKI.* Clients already trust its root. Put the
     certificate (with its chain) and the key in a directory on the host, mount it into the
     Caddy container, and replace the `tls` line in `docker/Caddyfile`:
     ```yaml
     # docker-compose.yml, under services.caddy.volumes
     - ./tls:/etc/caddy/tls:ro
     ```
     ```text
     tls /etc/caddy/tls/arch.crt /etc/caddy/tls/arch.key
     ```
   - *Caddy's internal certificate authority* (`ARCH_CADDY_TLS=internal`, the default). Caddy
     creates the authority on first start and issues the certificate itself. Copy the root
     certificate out and add it to the clients' trust stores (by group policy or your device
     management), or browsers warn on every visit:
     ```bash
     docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./arch-internal-root.crt
     ```
     The authority lives in the `caddy-data` volume, which the backup script archives with the
     others.

   For a name a public CA can reach, set `ARCH_CADDY_TLS` to an email address instead, and
   Caddy obtains the certificate by ACME.
2. **The plain-HTTP port closes.** Once `ARCH_SITE_ADDRESS` is set, compose publishes
   port 8000 on the Docker host's loopback only, so clients reach the app through Caddy
   alone. A port Docker publishes is not held back by a host firewall such as ufw, so
   the bind is what closes it. `ARCH_APP_BIND`, where `.env` states it, overrides the
   default: remove an `ARCH_APP_BIND=0.0.0.0` an older `.env` carries.
3. **State the transport.** `ARCH_AUTH_TRANSPORT=https` and the `https://` origin make the
   session cookie secure-only and end the TLP:GREEN cap of plain HTTP. Everyone logs in again
   after the change.
4. **Point clients at `https://`.** Bookmarks, and the URLs in MCP client
   configurations, change from `http://arch.intranet.example:8000` to
   `https://arch.intranet.example`.

**The client address behind the proxy.** The backend judges a request by the client's
address (for `ARCH_CLIENT_NETWORKS`, and as the source shown on a token's page). Behind
Caddy, the connection comes from Caddy, and Caddy reports the client in `X-Forwarded-For`.
The backend believes that header only from Caddy's own address on the compose network:
compose gives Caddy the fixed address `ARCH_CADDY_ADDRESS` (default `172.30.53.10`, in the
subnet `ARCH_NETWORK_SUBNET`, default `172.30.53.0/24`) and names it as the one trusted
proxy. A forwarding header from any other peer is ignored. If that subnet collides with a
network on the Docker host, change both values in `.env`. `GET /api/access/me` answers the
address the backend sees for the request, and the administration page shows it, so the
setting can be checked from a client after the change.

Caddy passes the client's `Host` header through unchanged, so `ARCH_ALLOWED_HOSTS` keeps
naming the same host.

**Reachable from the internet.** The same setup serves a deployment that anybody can reach:
the content stays behind sign-in, and only the sign-in is reachable. What else to put in front of
it, and which settings matter, is in
[Network postures](access-configuration.md#network-postures).

**Another reverse proxy.** A proxy the organisation already runs works in place of Caddy.
It must pass the `Host` header through, set `X-Forwarded-For`, and leave `/api/events` and
`/mcp/` unbuffered. Name its address in `ARCH_TRUSTED_PROXIES`. For nginx:

```nginx
location / {
    proxy_pass http://arch-host:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_http_version 1.1;
    proxy_buffering off;          # the event stream and MCP stream their answers
    proxy_read_timeout 1h;
}
```

&nbsp;

## Whom one deployment serves

One deployment serves one organisation. It can serve several engagements from one server,
each a repository of its own with its own readers and writers
([Attaching an engagement](access-configuration.md#attaching-an-engagement)). Roles, groups
and spaces decide who reads and writes what inside it. They are access control within one
organisation's deployment. They do not isolate tenants from one another: every engagement
is served by the same process, from the same volumes, and administered by the same system
administrators. Clients whose work must stay confidential from each other get a deployment
each: a compose project with its own volumes, secrets, identity pepper and host name.

**System administrators are trusted with the assurance content.** A system administrator
holds no clearance by default, and can give themselves one. The deployment's operators must
therefore be people who may read the confidential assurance store. When an administrator
clears themselves, directly or through a group, every other system administrator is told at
their next login who did it, to which level and when.

**One backend process.** The request limits (heavy operations in flight, writes per minute per
credential and per account) are counted inside the backend process
([`limits:`](configuration.md#limits--request-rates-where-accounts-are-served)). A deployment
runs one `app` container with one backend process. Do not scale the `app` service to several
replicas behind the published port: each would count on its own, and each would multiply the
limits.

**Process isolation.** The container runs the backend as the unprivileged user `arch`
(uid 10001), with a read-only root filesystem, no Linux capabilities and `no-new-privileges`,
as described under [What runs](#what-runs). Its healthcheck asks `/health`, which answers only
whether the backend serves. A deployment for another client runs in a container and compose
project of its own, never beside the first one's volumes.

&nbsp;

## Resource limits

The container is limited to `ARCH_MEMORY_LIMIT` (default `3g`). Most of the memory goes
to PlantUML: one long-lived Java process per output kind (SVG, PNG and the syntax check),
each started on the first render that needs it. The image sets two variables for them:

| Variable | Image default | Effect |
|---|---|---|
| `ARCH_PLANTUML_MAX_HEAP` | `512m` | Heap ceiling for each PlantUML process. A diagram whose picture needs more is reported as not drawn |
| `ARCH_PLANTUML_IDLE_SECONDS` | `60` | An unused process is stopped after this long and its memory returned |

What the container used with the bundled self-describing model (56 diagrams), every
diagram drawn as SVG and as PNG by six concurrent clients, measured with
`tools/deployment/measure_render_memory.py`:

| State | Memory |
|---|---|
| Started, before any render | about 180 MB |
| During the render load, SVG and PNG processes running | about 760 MB (about 810 MB without a heap ceiling) |
| A minute after the last render, the processes stopped | about 200 MB |

The 3 GB default leaves room for the worst case rather than this load: three processes at
their 512 MB heap ceiling plus their non-heap memory, about 2 GB, beside the backend and
its index. A repository with larger diagrams than these reaches the ceiling sooner.

Raise `ARCH_MEMORY_LIMIT` when you raise the heap ceiling, by three times the increase.
A container that exceeds its limit is stopped by the kernel and restarted by Docker,
which interrupts every user at once.

&nbsp;

## Volumes and backup

Each volume holds one kind of state, and each is backed up on its own:

| Volume | Mounted at | Holds | Backed up |
|---|---|---|---|
| `arch-data` | `/data` | the cloned engagement and enterprise repositories, with uncommitted edits | as files; **cleartext** |
| `arch-identity` | `/app/.arch-identity` | with accounts: the identity store (accounts, sessions, tokens), the decision log, and the policy sets with the record of which one is active | by `arch-identity backup` |
| `arch-identity-journal` | `/app/.arch-identity-journal` | with accounts: the revocation journal, which a restore of the identity store replays | as files |
| `arch-assurance` | `/app/.arch-assurance` | the encrypted SQLCipher assurance store | by `arch-assurance backup` |
| `arch-home` | `/home/arch` | the credential vault holding the store's key (encrypted with the master password), pinned SSH host keys, guidance cache | as files |
| `arch-state` | `/app/.arch` | resolved workspace state and the backend's runtime state | as files |
| `arch-models` | `/app/models` | the embedding model for semantic search | no; downloaded again when needed |

The identity store and the revocation journal sit on separate volumes so that losing or restoring
one leaves the other: a restored store is brought up to date from the journal. Where they are is set
in the image's settings template (`auth.identity_store`, `auth.revocation_journal`). The artifact
index is not on any volume. It is held in memory and rebuilt from the repositories on every start.

### Taking a backup

`docker/backup-volumes.sh` takes a backup while the deployment serves:

```bash
docker/backup-volumes.sh backup  /srv/backups/arch/2026-11-27
```

It writes one item per kind of state into the directory:

| Item | Taken by | When |
|---|---|---|
| `identity/` | `arch-identity backup`: each database copied whole by SQLite's online backup | with accounts |
| `assurance-store.db` | `arch-assurance backup`: the store copied by SQLite's online backup, still encrypted | with the SQLCipher store |
| `arch-data.tar.gz`, `arch-identity-journal.tar.gz`, `arch-home.tar.gz`, `arch-state.tar.gz` | an archive of the volume, taken while the app is paused | always |
| `caddy-data.tar.gz` | the same, with Caddy paused: its internal CA and certificates, so clients keep trusting the same root after a restore | always |
| `MANIFEST` | the date and the image version | always |

The databases keep their newest commits in a write-ahead log beside the database file, so a copy of
their files taken while the backend writes can miss those commits or mix two moments. The script
never archives them as files: each is copied through SQLite, and holds everything committed before
the copy began. The other volumes are archived with the app paused for the seconds the archives
take, so each archive is one moment of its files; the app resumes afterwards, also when an archive
fails.

[Backup and restore](access-configuration.md#backup-and-restore) describes the identity store's
side for every kind of installation.

### Restoring

Stop the app, restore, and start it:

```bash
docker compose stop app
docker/backup-volumes.sh restore /srv/backups/arch/2026-11-27
docker compose up -d
```

Restore empties each volume that has an item in the backup and puts the item back; a volume without
one is left as it is. Then it runs `arch-identity restore`, which applies every revocation the
journal recorded since the backup and ends every session and token: people log in again and make
new tokens. The revocation journal is restored only into an empty volume. A journal that survived
holds the revocations made after the backup, and an older copy would undo them.

Restore the identity store only this way. A store copied back into the volume by hand would bring
back sessions and tokens that were ended after the backup; the backend refuses to start over one and
names the command.

Into a new Docker host or a new compose project, the same three commands work: the volumes are
created by the restore. Restore with the same image version the backup was taken with (the
`MANIFEST` records it), or a later one, whose entrypoint upgrades the formats on start.

### What a backup does not contain

- **The secrets.** Keep `./secrets` apart from the backups, and back it up on its own. The vault in
  `arch-home` opens only with the master password, so an assurance backup without it cannot be
  read. Lose the master password and the store is lost with it, unless the recovery key exported
  with `arch-assurance export-key` is kept somewhere safe. Lose the identity pepper and every
  session and token stops working; accounts and passwords are unaffected.
- **The artifact index**, which every start rebuilds.
- **`arch-models`** and Caddy's `caddy-config`, which are written again when needed.

`arch-data` holds the repositories in cleartext. Store the backups where only the people
who may read those engagements can read them.

&nbsp;

## Connecting MCP clients

Point any MCP client at the served HTTP endpoints (no per-client backend). On the
intranet setup that is `http://arch.intranet.example:8000`; with the `https` profile:

```json
{
  "mcpServers": {
    "arch-repo-read":  { "url": "https://arch.intranet.example/mcp/read" },
    "arch-repo-write": { "url": "https://arch.intranet.example/mcp/write" }
  }
}
```

The STDIO bridges (`arch-mcp-stdio-read`, …) can also attach to the shared
backend instead of starting their own — set
`ARCH_MCP_BACKEND_URL=https://arch.intranet.example` in the client's server entry. See
[Interfaces & MCP](../03-modeling/interfaces-and-mcp.md).

&nbsp;

## Operations

```bash
docker compose logs -f app            # follow backend logs
docker compose exec app arch-assurance status   # store + unlock state
docker compose up -d --build          # rebuild from the checkout as it stands
uv run arch-update --commit           # update the checkout to a release, then the image and the volumes
docker/backup-volumes.sh backup backups/$(date +%F)   # back up every volume while serving
docker compose down                   # stop (named volumes persist)
```

Health is exposed at `/health` and wired into the container `HEALTHCHECK`. What each
volume holds, and how to back them up, is under [Volumes and backup](#volumes-and-backup).

**Updating to a release.** On the host, [`arch-update`](software-update.md) verifies the release,
moves the checkout, builds the image, stops the container, runs the data upgrade inside the new
image against the volumes, starts the container and verifies the served version; the previous image
is kept under its version for a rollback. The restart-time upgrade below is then a no-op that
doubles as the check that the volumes are current.

**Repository format upgrade on every restart.** Before starting the backend, the
entrypoint runs `arch-repair upgrade --commit` against the resolved workspace
roots — the guard that refuses to run against a repo a live backend is serving
always passes here, since this *is* the process about to start that backend. A
repo already on the current format sees zero writes (a true no-op), so this is
safe on every single restart, not just after `docker compose pull`. Findings
are applied, indexes rebuilt, and `.arch-repo/config.yaml` stamped
automatically. Uncommitted model edits (the normal state of an actively-used
repo) never block this — a step reads whatever is currently on disk and
carries it forward, so nothing is lost; an unrecoverable pending transaction
is the only thing besides a live backend that aborts startup, since that
signals actual inconsistency rather than ordinary in-progress work. Controlled
by:

| Variable | Default | Effect |
|---|---|---|
| `ARCH_REPAIR_UPGRADE` | `true` | Set `false` to skip the check entirely (run `arch-repair upgrade` manually instead) |

The entrypoint passes the container's live settings file explicitly (`--settings`;
it also exports `ARCH_SETTINGS_PATH` for tools that consult it), so the upgrade
discovers the deployment's operational targets
(guidance cache, signal stores, assurance store) — not just the repositories —
and halts with the report on any non-zero exit rather than serving on stale
formats. Note the distinction from `ARCH_SETTINGS_FILE` in `.env`: that is the
**host-side** path Compose bind-mounts onto `/app/config/settings.yaml`, the
template; it is never meaningful inside the container. See the
[upgrade guide](upgrade-guide.md#docker-upgrade-before-serving) for the exit
mapping and worked report examples, and the
[CLI reference](cli-and-backend.md#repository-maintenance) for flags and the
`--json` report contract used for scripted checks.

&nbsp;

## Logs and retention

The backend writes its log to standard output, so Docker's logging driver collects it:
`docker compose logs app` reads it. `docker-compose.yml` sets the `json-file` driver to keep at most
three files of 10 MB each, about the last 30 MB of log; change `logging.options` there, or point the
driver at the organisation's log collector, to keep it longer.

Every login is one entry in that log, a success at `INFO` and a refusal at `WARNING`. An entry names
the method (`password`, `single-sign-on` or `password-link`), the account's opaque id, the client
address and, for a refusal, its reason. Where the login names no account, the account is `unknown`.
No entry carries a password, or what was typed for a login that names no account.

Three stores keep records about people, each with a retention of its own, set in the `auth` section
([Every `auth.*` setting](access-configuration.md#every-auth-setting)):

| Record | Setting | Default |
|---|---|---|
| The decision log: who was allowed or refused what, and when | `auth.decision_log_retention_days` | 180 days |
| A disabled account's name, e-mail address and password hash | `auth.deactivated_retention_days` | 90 days after it was disabled |
| The revocation journal (opaque ids only) | `auth.revocation_journal_retention_days` | as long as backups are kept |

State how long backups of the identity store are kept with `auth.declared_backup_retention_days`.
The backend warns at start when the journal is kept for less, because a restore from an older
backup could then bring back a credential that was revoked. Only system administrators read the
decision log.

---

*See also: [Installation & Setup](../02-installation.md) · [Configuration Reference](configuration.md)*

# Licensing

## The project's own license

Architectonic is published under the **MIT License** — see [`LICENSE`](../../LICENSE) at the
repository root. You may use, modify, and distribute it, including for commercial purposes and
integration into commercial products, subject only to preserving the copyright and permission
notice.

The SPDX identifier for the project is `MIT`. The license file rides in every artifact adopters
receive: the source tree, the Docker image (`/app/LICENSE`), and any published Python
wheel/sdist (`license-files`).

&nbsp;

## Third-party components

Architectonic bundles, links, or invokes third-party components, each under its own license. All
are compatible with MIT redistribution — the stack is permissive (MIT/BSD/Apache/ISC/PSF), with a
few weak-copyleft components used at arm's length or unmodified, and no strong-copyleft component
linked into the project's own code.

The source repository carries no third-party binaries. A build fetches them: the Debian packages
through `apt-get` during `docker build`, Graphviz from its upstream release source, the PlantUML jar
from Maven Central, the Python libraries from PyPI.

**The project also publishes the built image, and that image conveys these binaries.** It carries
[`THIRD-PARTY-NOTICES.md`](../../THIRD-PARTY-NOTICES.md), the licence texts under `licenses/texts/`,
and `licenses/CORRESPONDING-SOURCE.md`, written when the image is built, which names the exact source
of every third-party binary in it: the Graphviz release and the SHA-256 of its source archive, the
Debian package the Java runtime was cut from, the PlantUML release, and the source package and version
of every Debian package installed.

### The source of each release's image

Each GitHub release carries a copy of all of that source, as the asset
`architectonic-image-source-<version>.tar`. The release workflow assembles it from the image it is about
to publish and pushes the image only after the release holds it. It contains:

- `debian/`: every Debian source package the image carries a build of, at the installed version, as
  Debian's archive serves it: the `.dsc`, signed by its maintainer, and the archives it lists;
- `graphviz/` and `plantuml/`: the Graphviz release source and the source archive of the PlantUML
  release tag, as their upstreams publish them;
- `CORRESPONDING-SOURCE.md`, the image's own statement; `sources.tsv`, the source packages it was
  assembled against; and a `README.md`.

The Dockerfile that built the image, with the steps that build Graphviz and cut the Java runtime, is in
the repository at the release's tag.

To check a copy:

1. `sha256sum --check --ignore-missing SHA256SUMS` beside the downloaded asset, and
   `gh attestation verify architectonic-image-source-<version>.tar --repo <owner>/<repository>` for the
   build-provenance attestation the release makes for each of its assets.
2. Inside it, `dscverify` (from Debian's `devscripts`) checks each `.dsc` against Debian's keyrings;
   each `.dsc` states the SHA-256 of every archive it lists; the Graphviz and PlantUML archives have the
   digests `CORRESPONDING-SOURCE.md` gives.
3. In a checkout of the release's tag,
   `uv run python -m src.infrastructure.bootstrap.image_source_bundle verify architectonic-image-source-<version>.tar`
   does the digest and completeness checks of step 2 at once, except the signatures.

The authoritative, generated list is [`THIRD-PARTY-NOTICES.md`](../../THIRD-PARTY-NOTICES.md) at the
repository root (shipped in the wheel and in the image). It states what a build assembles, under what
terms, where the published image says each copyleft component's source is, and why none of it reaches
Architectonic's own code. Its closing section covers publishing an image of your own. Reference copies
of the copyleft licence texts are in [`licenses/texts/`](../../licenses/texts/).

### Notable components

- **PlantUML** (diagram rendering) is GPLv3. The jar is not in this repository — `get-plantuml`
  downloads the unmodified official build from Maven Central — and it is invoked as a **separate
  process** (`java -jar`). Two independent reasons it does not reach project code: running a
  separate process forms no combined work, and §5's aggregate clause covers an image holding the
  jar beside MIT code.
- **OpenJDK** (the image's Java runtime, cut by `jlink` from Debian's JDK) and **git** are GPL-2.0,
  from Debian. The Classpath Exception is about linking against the class libraries, which nothing
  here does; running a program on a JRE needs no permission at all (GPLv2 §0).
- **Graphviz** (EPL-1.0, per-Contribution weak copyleft), built unmodified from its upstream release
  source in the image build, and the **cvss** library (LGPLv3+, an ordinary runtime import from PyPI,
  replaceable with `pip install`) are weak-copyleft, both used unmodified and neither vendored.

### If you publish an image of your own

You then convey those binaries, as the project does with its own image. The Dockerfile writes
`licenses/CORRESPONDING-SOURCE.md` into every image it builds, so an unmodified build carries the same
statement for the versions it assembled. To carry the source itself beside your image, as the project's
releases do, run
`python -m src.infrastructure.bootstrap.image_source_bundle produce --output /out` as root inside it, with a
directory of yours mounted at `/out`. It needs more than that if you **modify** one of the copyleft
components, or **compile against** one instead of invoking it: the corresponding source is then yours
to supply. Leave them unmodified, pin the base image by digest, and keep the notices file and
`licenses/` in the image. The notices file's closing section covers this per licence family.

### Bringing your own Java runtime

PlantUML needs a Java runtime, and which one is entirely the deployer's choice. The
executable is resolved in this order:

1. **`ARCH_JAVA`** — an explicit path to a `java` executable (environment variable);
2. **`JAVA_HOME`** — resolved as `$JAVA_HOME/bin/java`;
3. **`java`** on `PATH`.

So a deployment can substitute any compatible JRE — a distribution package, a
vendor build, or a minimized custom runtime — without changing configuration files
or the shipped default.

&nbsp;

## How the inventory stays honest

Per-ecosystem inventories live under [`licenses/`](../../licenses/):

- `python.json` and `npm.json` are **generated** by
  `tools/licensing/check_licenses.py --ecosystem python|npm --write` from the actually-installed
  dependency metadata, and each entry is classified against an allow/deny policy.
- `native.json` records the non-package components (bundled jar, system libraries the
  runtime links or invokes) that no package manager can enumerate.
- `THIRD-PARTY-NOTICES.md` is **generated from all three** by `tools/licensing/generate_notices.py`.

CI enforces this on every push (the `licenses` job):

```bash
uv run python tools/licensing/check_licenses.py --ecosystem python --check   # drift + denied/unknown/unacknowledged
uv run python tools/licensing/check_licenses.py --ecosystem npm --check
uv run python tools/licensing/generate_notices.py --check                    # notices stale vs. inventories,
                                                                             # and every cited license text present
```

`--check` fails on any inventory drift, and on any component whose license is not
affirmatively classified as compatible — so a new dependency with a problematic or
unrecognized license cannot land silently.

**After changing dependencies** (Python or npm), regenerate and commit:

```bash
uv run python tools/licensing/check_licenses.py --ecosystem python --write
uv run python tools/licensing/check_licenses.py --ecosystem npm --write
uv run python tools/licensing/generate_notices.py --write
```

A change to a bundled or system-level component is recorded by editing
`licenses/native.json` directly, then regenerating the notices.

&nbsp;

## Dependency vulnerability posture

License compliance and vulnerability exposure are tracked separately. Dependency CVEs
are monitored with OSV-based scanning, and the project dogfoods its own
security-signals capability: SBOMs of the backend and the GUI are ingested as signal
snapshots against the corresponding self-model components (see
[Security signals](../04-assurance/security-signals.md)). This records the posture at a
point in time — it is not a warranty; consumers with their own compliance obligations
should scan the versions they actually deploy.

&nbsp;

*Not legal advice.* The classifications record each component's compatibility with MIT
redistribution as assessed by this project; where your own obligations require it,
verify independently against the versions you deploy.

---

*See also: [Installation & Setup](../02-installation.md) · [Docker Compose deployment](docker-compose.md)*

# Kubernetes and Azure Deployment

The Helm chart in `deploy/helm/architectonic` runs the container image that serves
the GUI, REST API, and MCP endpoints. The Terraform modules in `deploy/terraform`
provision Azure services and install the same chart on AKS.

## Prepare the cluster

- Use a cluster with dynamic provisioning for ReadWriteOnce claims. For snapshot
  backups, install the CSI snapshot controller and CRDs, and use a storage driver
  with crash-consistent snapshots.
- For HTTPS, install the F5 NGINX Ingress Controller and cert-manager. Point the
  host name at the controller and configure a cert-manager ClusterIssuer, or supply
  an existing TLS Secret.
- Use a network plugin that enforces Kubernetes NetworkPolicy. In the chart values,
  set the controller and DNS pod selectors to match your cluster. Allow outbound
  traffic to the git server, identity provider and mail relay you use. NetworkPolicy
  uses selectors and CIDRs. Use your platform's egress gateway if these dependencies
  need hostname-based rules.

The chart uses one replica and the Deployment's `Recreate` strategy. A normal upgrade
stops the old pod before starting the new one. Expect an interruption while the new
pod upgrades its storage and builds its index. The chart requests one CPU and 3 GiB
of memory and limits the container to one CPU and 4 GiB.

Run one backend pod per data volume. ReadWriteOnce permits multiple pods on the same
node to mount a claim. The backend enforces exclusive ownership with file locks in
its workspace state directory and in the enabled local assurance store's directory.
If another pod holds either lock, startup exits with a non-zero status and logs
`Backend data directory <directory> is already in use` with the holder's PID when recorded.

## Install the chart

Check out the release tag you want to run. From the checkout, create the namespace
and a Secret from credential files:

```bash
kubectl create namespace architectonic
kubectl -n architectonic create secret generic architectonic-credentials \
  --from-file=identity-pepper=./secrets/identity-pepper \
  --from-file=git-token=./secrets/git-token
```

Keep the identity pepper for the life of the deployment. Generate and store it as
described under [The identity pepper](access-configuration.md#the-identity-pepper).
The chart takes either a Kubernetes Secret or an ExternalSecret. With External
Secrets Operator installed, set `secrets.external.enabled`, its store name and
kind, and `secrets.external.remoteKeys` for the keys the app uses.

Save a values file such as `production.yaml`. Replace the host, git URL, controller
and DNS selectors, issuer, and egress addresses with the ones for your deployment:

```yaml
workspace:
  engagement:
    git:
      url: https://git.example.org/architecture/engagement.git
      branch: main
      path: /data/engagement

ingress:
  enabled: true
  hosts: [architecture.example.org]
  clusterIssuer: production-issuer

secrets:
  files:
    ARCH_GIT_HTTPS_TOKEN_FILE: git-token

networkPolicy:
  git:
    - to:
        - ipBlock:
            cidr: 192.0.2.20/32
      ports:
        - protocol: TCP
          port: 443
```

Give the chart your workspace declaration, with clone paths under `/data`. Add
enterprise and additional engagement repositories as in the
[Docker Compose configuration model](docker-compose.md#configuration-model).
The chart writes the workspace and settings to ConfigMaps. Use the first Ingress
host as the canonical browser origin. The chart allows the configured hosts and
keeps response buffering off for the event and MCP streams. Set
`settings.auth.trusted_proxies` to the ingress controller's proxy addresses if the
backend should use the forwarded client address.

Map other credential files only when needed:

| Use | Chart values |
|---|---|
| Git over SSH | Set `secrets.files.ARCH_GIT_SSH_KEY` to the deploy key's Secret key. |
| Single sign-on | Configure `settings.auth.oidc_issuer` and `settings.auth.oidc_client_id`. Map `ARCH_OIDC_CLIENT_SECRET_FILE` under `secrets.files`. |
| SMTP with authentication | Configure `settings.mail`. Map `ARCH_MAIL_PASSWORD_FILE` under `secrets.files`. |
| Encrypted assurance store | Set `assurance.enabled: true` and add `assurance-master-password` to the Secret. Set `persistence.assurance.separate: true` for a dedicated claim. |

Use `persistence.data.storageClass` and, for a separate assurance claim,
`persistence.assurance.storageClass` to select the CSI driver. The backup jobs
use `backup.snapshotClass` or the cluster's default class for that driver.

```bash
helm upgrade --install architectonic deploy/helm/architectonic \
  -n architectonic -f production.yaml --wait --timeout 30m
kubectl -n architectonic exec -it deployment/architectonic -- \
  arch-identity init-administrator --login admin
```

The release chart is also available as
`oci://ghcr.io/mbauer83/charts/architectonic`. Pass the product version with
`--version` when installing from the registry. The matching image is signed
with Cosign and carries an SBOM. Set `image.digest` to deploy a verified digest.

Open the host over HTTPS. MCP clients use the same host, for example
`https://architecture.example.org/mcp/read`. For connection details, see
[Interfaces & MCP](../03-modeling/interfaces-and-mcp.md).

## Backups and upgrades

The chart runs a nightly snapshot job by default. A pre-upgrade job takes snapshots
of the claims the current release uses and waits for them to be ready before Helm
updates the deployment. The official backups for the Kubernetes installation
are CSI `VolumeSnapshot` objects. Choose a driver that captures a whole volume at
one instant so that the SQLCipher database and its write-ahead log recover together.
The data claim and a separate assurance claim are captured independently. Schedule
a maintenance window and stop writes when you need both claims at the same instant.

List the snapshots for a release with:

```bash
kubectl -n architectonic get volumesnapshots \
  -l app.kubernetes.io/instance=architectonic
```

The snapshots are labelled by backup job. Set a retention schedule for them and
test recovery before relying on them. Keep copies of secrets and off-cluster
backups under separate custody. The claims contain cleartext repository data and
the encrypted assurance store.

To recover, stop the Deployment and provision new claims from the chosen ready
snapshots. Use the old image version or a later compatible version. Point
`persistence.data.existingClaim` and, where used,
`persistence.assurance.existingClaim` at the recovered claims. With accounts, use
the identity restore procedure to replay revocations and end sessions and tokens
before serving the recovered volume. Preserve the latest surviving revocation
journal when restoring an older snapshot. See [Backup and restore](access-configuration.md#backup-and-restore)
and [Kubernetes Volume Snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/).

Upgrade by installing the chart from the new release tag with the same deployment
values. The image entrypoint upgrades persisted formats before it opens the backend
port. Helm controls the version. The startup, readiness and liveness probes use
`/health`. The startup probe allows 20 minutes for upgrades and indexing.

## Deploy on Azure

The worked example is under `deploy/terraform/examples/aks`. The two stages can
use separate state. Run both from the same release tag. The foundation stage can
create an AKS cluster or use an existing one. The example expects an existing
resource group, an Azure DNS zone, and an IPv4 address reserved for the ingress
controller. An existing cluster needs the Azure Disk CSI driver, the snapshot
controller, the OIDC issuer, workload identity, and a network policy engine.
Install F5 NGINX Ingress, cert-manager with a ClusterIssuer, and External Secrets
Operator before running the application stage.

1. In `foundation/`, copy `example.tfvars` to `deployment.auto.tfvars` and set your
   resource names. Remove `existing_aks` to create a cluster. Configure Azure
   credentials and your Terraform state backend, then run `terraform init` and
   review `terraform plan` before applying. This stage creates the DNS record,
   Key Vault, the identity External Secrets uses to read it, the Entra application,
   and the private Blob container for off-cluster backup archives.
2. In Key Vault, populate the Secret keys from the example. Create a client
   credential for the registered Entra application and store it as
   `oidc-client-secret`. Store the pepper and git token as `identity-pepper` and
   `git-token`. The issuer is tenant-specific. The registered callback is
   `https://<host>/api/access/sso/callback`.
3. Configure your kubeconfig for the resulting cluster. In `application/`, copy
   `example.tfvars` to `deployment.auto.tfvars` and set the kubeconfig, context,
   and ClusterIssuer. From the example directory, transfer the nonsecret output:

   ```bash
   terraform -chdir=foundation output -json application |
     jq '{foundation: .}' > application/foundation.auto.tfvars.json
   ```

4. Edit `application/values.yaml` for your repositories and network allowlists.
   In `application/`, run `terraform init`, review the plan, and apply. This
   stage creates the Azure Disk classes and SecretStore and installs the chart.
   Create the first administrator as shown under [Install the chart](#install-the-chart).

For off-cluster recovery, export archives from verified snapshots and copy them
to the Blob container using an identity with Blob data permissions. The chart's
scheduled and pre-upgrade jobs retain snapshots through the CSI driver. Configure
your export process and Blob retention policy separately.

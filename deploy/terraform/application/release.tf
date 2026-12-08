resource "helm_release" "architectonic" {
  name      = "architectonic"
  namespace = kubernetes_namespace_v1.app.metadata[0].name
  chart     = "${path.module}/../../helm/architectonic"
  wait      = true
  timeout   = 1800

  values = [
    var.chart_values,
    yamlencode({
      ingress = {
        enabled       = true
        clusterIssuer = var.cluster_issuer
        hosts         = [var.foundation.hostname]
      }
      settings = {
        auth = {
          mode           = "required"
          oidc_client_id = var.foundation.oidc_client_id
          oidc_issuer    = "https://login.microsoftonline.com/${var.foundation.tenant_id}/v2.0"
        }
      }
      persistence = {
        data = {
          storageClass = kubernetes_storage_class_v1.data.metadata[0].name
        }
        assurance = {
          storageClass = kubernetes_storage_class_v1.data.metadata[0].name
        }
      }
      backup = {
        enabled       = true
        snapshotClass = kubernetes_manifest.snapshot_class.manifest.metadata.name
      }
      secrets = {
        files = {
          ARCH_OIDC_CLIENT_SECRET_FILE = "oidc-client-secret"
        }
        external = {
          enabled    = true
          storeName  = kubernetes_manifest.secret_store.manifest.metadata.name
          remoteKeys = var.key_vault_secret_names
        }
      }
    }),
  ]
}

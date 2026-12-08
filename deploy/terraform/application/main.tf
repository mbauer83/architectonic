locals {
  storage_class  = "architectonic-${var.foundation.namespace}"
  snapshot_class = local.storage_class
}

resource "kubernetes_namespace_v1" "app" {
  metadata {
    name = var.foundation.namespace
  }
}

resource "kubernetes_storage_class_v1" "data" {
  metadata {
    name = local.storage_class
  }
  storage_provisioner    = "disk.csi.azure.com"
  reclaim_policy         = "Retain"
  volume_binding_mode    = "WaitForFirstConsumer"
  allow_volume_expansion = true
  parameters = {
    skuName = "Premium_ZRS"
  }
}

resource "kubernetes_manifest" "snapshot_class" {
  manifest = {
    apiVersion = "snapshot.storage.k8s.io/v1"
    kind       = "VolumeSnapshotClass"
    metadata = {
      name = local.snapshot_class
    }
    driver         = "disk.csi.azure.com"
    deletionPolicy = "Delete"
  }
}

resource "kubernetes_service_account_v1" "secrets" {
  metadata {
    name      = var.foundation.secrets_account_name
    namespace = kubernetes_namespace_v1.app.metadata[0].name
    annotations = {
      "azure.workload.identity/client-id" = var.foundation.secrets_identity_id
      "azure.workload.identity/tenant-id" = var.foundation.tenant_id
    }
  }
  automount_service_account_token = false
}

resource "kubernetes_manifest" "secret_store" {
  manifest = {
    apiVersion = "external-secrets.io/v1"
    kind       = "SecretStore"
    metadata = {
      name      = "architectonic"
      namespace = kubernetes_namespace_v1.app.metadata[0].name
    }
    spec = {
      provider = {
        azurekv = {
          authType = "WorkloadIdentity"
          vaultUrl = var.foundation.key_vault_url
          tenantId = var.foundation.tenant_id
          serviceAccountRef = {
            name = kubernetes_service_account_v1.secrets.metadata[0].name
          }
        }
      }
    }
  }
}

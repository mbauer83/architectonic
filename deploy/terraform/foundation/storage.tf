resource "azurerm_key_vault" "credentials" {
  name                       = var.key_vault_name
  location                   = data.azurerm_resource_group.deployment.location
  resource_group_name        = data.azurerm_resource_group.deployment.name
  tenant_id                  = data.azurerm_client_config.current.tenant_id
  sku_name                   = "standard"
  rbac_authorization_enabled = true
  purge_protection_enabled   = true
}

resource "azurerm_user_assigned_identity" "secrets" {
  name                = "${var.name}-secrets"
  location            = data.azurerm_resource_group.deployment.location
  resource_group_name = data.azurerm_resource_group.deployment.name
}

resource "azurerm_federated_identity_credential" "secrets" {
  name                      = "external-secrets"
  user_assigned_identity_id = azurerm_user_assigned_identity.secrets.id
  audience                  = ["api://AzureADTokenExchange"]
  issuer                    = local.cluster.oidc_issuer_url
  subject                   = "system:serviceaccount:${var.namespace}:${local.secrets_service_account}"

  lifecycle {
    precondition {
      condition     = try(length(local.cluster.oidc_issuer_url) > 0, false)
      error_message = "The AKS cluster needs an OIDC issuer and workload identity."
    }
  }
}

resource "azurerm_role_assignment" "secrets" {
  scope                = azurerm_key_vault.credentials.id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_user_assigned_identity.secrets.principal_id
}

resource "azurerm_storage_account" "backups" {
  name                            = var.backup_storage_account_name
  location                        = data.azurerm_resource_group.deployment.location
  resource_group_name             = data.azurerm_resource_group.deployment.name
  account_tier                    = "Standard"
  account_replication_type        = "ZRS"
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false
  min_tls_version                 = "TLS1_2"

  blob_properties {
    versioning_enabled = true
    delete_retention_policy {
      days = 30
    }
    container_delete_retention_policy {
      days = 30
    }
  }
}

resource "azurerm_storage_container" "backups" {
  name                  = "backups"
  storage_account_id    = azurerm_storage_account.backups.id
  container_access_type = "private"
}

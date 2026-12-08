output "cluster" {
  description = "Cluster name and resource group for configuring Kubernetes clients."
  value = {
    name                = local.cluster.name
    resource_group_name = local.cluster.resource_group_name
  }
}

output "application" {
  description = "Nonsecret configuration consumed by the Kubernetes stage."
  value = {
    namespace            = var.namespace
    hostname             = local.host
    tenant_id            = data.azurerm_client_config.current.tenant_id
    key_vault_url        = azurerm_key_vault.credentials.vault_uri
    secrets_identity_id  = azurerm_user_assigned_identity.secrets.client_id
    secrets_account_name = local.secrets_service_account
    oidc_client_id       = azuread_application.oidc.client_id
  }
}

output "backup_storage" {
  description = "Private Blob container for off-cluster backup archives."
  value = {
    account_name = azurerm_storage_account.backups.name
    container    = azurerm_storage_container.backups.name
    container_id = azurerm_storage_container.backups.id
  }
}

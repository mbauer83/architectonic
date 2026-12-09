provider "azurerm" {
  features {}
}

provider "azuread" {}

module "foundation" {
  source                      = "../../../foundation"
  name                        = "architectonic"
  resource_group_name         = var.resource_group_name
  existing_aks                = var.existing_aks
  dns                         = var.dns
  key_vault_name              = var.key_vault_name
  backup_storage_account_name = var.backup_storage_account_name
}

output "cluster" {
  description = "Cluster to connect to for the application stage."
  value       = module.foundation.cluster
}

output "application" {
  description = "Pass this object as foundation to the application example."
  value       = module.foundation.application
}

output "backup_storage" {
  description = "Private Blob container for off-cluster backup archives."
  value       = module.foundation.backup_storage
}

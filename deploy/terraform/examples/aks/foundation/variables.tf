variable "resource_group_name" {
  description = "Azure resource group for the environment."
  type        = string
}

variable "existing_aks" {
  description = "Use an existing AKS cluster, or null to create one."
  type = object({
    name                = string
    resource_group_name = string
  })
  default = null
}

variable "dns" {
  description = "Azure DNS zone, relative record name, and reserved Ingress IPv4 address."
  type = object({
    zone                = string
    resource_group_name = string
    record              = string
    ingress_ipv4        = string
  })
}

variable "key_vault_name" {
  description = "Globally unique Key Vault name."
  type        = string
}

variable "backup_storage_account_name" {
  description = "Globally unique Azure Storage account name."
  type        = string
}

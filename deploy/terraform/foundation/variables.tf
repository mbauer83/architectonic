variable "name" {
  description = "Name prefix for the Azure resources."
  type        = string
}

variable "resource_group_name" {
  description = "Existing resource group for the deployment resources and any new cluster."
  type        = string
}

variable "existing_aks" {
  description = "Existing AKS cluster with its OIDC issuer and workload identity enabled. Null creates a cluster."
  type = object({
    name                = string
    resource_group_name = string
  })
  default = null
}

variable "aks_node_count" {
  description = "Number of system nodes in a new AKS cluster."
  type        = number
  default     = 2
}

variable "aks_vm_size" {
  description = "VM size of a new AKS cluster's system nodes."
  type        = string
  default     = "Standard_D4s_v5"
}

variable "dns" {
  description = "Existing Azure DNS zone, relative record name, and reserved Ingress IPv4 address."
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
  description = "Globally unique Storage Account name for private backup exports."
  type        = string
}

variable "namespace" {
  description = "Namespace in which the application stage deploys."
  type        = string
  default     = "architectonic"
}

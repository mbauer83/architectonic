data "azurerm_client_config" "current" {}

data "azurerm_resource_group" "deployment" {
  name = var.resource_group_name
}

data "azurerm_kubernetes_cluster" "existing" {
  count               = var.existing_aks == null ? 0 : 1
  name                = var.existing_aks.name
  resource_group_name = var.existing_aks.resource_group_name
}

resource "azurerm_kubernetes_cluster" "new" {
  count                     = var.existing_aks == null ? 1 : 0
  name                      = var.name
  location                  = data.azurerm_resource_group.deployment.location
  resource_group_name       = data.azurerm_resource_group.deployment.name
  dns_prefix                = var.name
  oidc_issuer_enabled       = true
  workload_identity_enabled = true

  default_node_pool {
    name       = "system"
    node_count = var.aks_node_count
    vm_size    = var.aks_vm_size
  }

  identity {
    type = "SystemAssigned"
  }

  storage_profile {
    disk_driver_enabled         = true
    snapshot_controller_enabled = true
  }

  network_profile {
    network_plugin      = "azure"
    network_plugin_mode = "overlay"
    network_data_plane  = "cilium"
  }
}

locals {
  cluster = {
    name = var.existing_aks == null ? azurerm_kubernetes_cluster.new[0].name : data.azurerm_kubernetes_cluster.existing[0].name
    resource_group_name = var.existing_aks == null ? (
      azurerm_kubernetes_cluster.new[0].resource_group_name
    ) : var.existing_aks.resource_group_name
    oidc_issuer_url = var.existing_aks == null ? (
      azurerm_kubernetes_cluster.new[0].oidc_issuer_url
    ) : data.azurerm_kubernetes_cluster.existing[0].oidc_issuer_url
  }
  host                    = "${var.dns.record}.${var.dns.zone}"
  secrets_service_account = "architectonic-secrets"
}

resource "azurerm_dns_a_record" "ingress" {
  name                = var.dns.record
  zone_name           = var.dns.zone
  resource_group_name = var.dns.resource_group_name
  ttl                 = 300
  records             = [var.dns.ingress_ipv4]
}

resource "azuread_application" "oidc" {
  display_name     = "${var.name}-oidc"
  sign_in_audience = "AzureADMyOrg"
  owners           = [data.azurerm_client_config.current.object_id]

  web {
    redirect_uris = ["https://${local.host}/api/access/sso/callback"]
  }
}

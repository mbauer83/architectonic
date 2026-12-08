provider "kubernetes" {
  config_path    = var.kubeconfig
  config_context = var.kube_context
}

provider "helm" {
  kubernetes = {
    config_path    = var.kubeconfig
    config_context = var.kube_context
  }
}

module "application" {
  source                 = "../../../application"
  foundation             = var.foundation
  cluster_issuer         = var.cluster_issuer
  key_vault_secret_names = var.key_vault_secret_names
  chart_values           = file("${path.module}/values.yaml")
}

variable "foundation" {
  description = "The application output of the Azure foundation module."
  type = object({
    namespace            = string
    hostname             = string
    tenant_id            = string
    key_vault_url        = string
    secrets_identity_id  = string
    secrets_account_name = string
    oidc_client_id       = string
  })
}

variable "cluster_issuer" {
  description = "Name of the cert-manager ClusterIssuer to use for the Ingress."
  type        = string
}

variable "key_vault_secret_names" {
  description = "Map from the chart's Secret keys to existing Key Vault secret names."
  type        = map(string)
  default = {
    identity-pepper    = "identity-pepper"
    oidc-client-secret = "oidc-client-secret"
  }
}

variable "chart_values" {
  description = "Helm values as YAML for the workspace, network allowlists and additional app settings."
  type        = string
}

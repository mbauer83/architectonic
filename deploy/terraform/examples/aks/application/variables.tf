variable "kubeconfig" {
  description = "Path to a kubeconfig for the deployed cluster."
  type        = string
}

variable "kube_context" {
  description = "Context in that kubeconfig for the deployed cluster."
  type        = string
}

variable "foundation" {
  description = "The application output of the foundation example."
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
  description = "Name of an existing cert-manager ClusterIssuer."
  type        = string
}

variable "key_vault_secret_names" {
  description = "Existing Key Vault secret names by Kubernetes Secret key."
  type        = map(string)
  default = {
    identity-pepper    = "identity-pepper"
    oidc-client-secret = "oidc-client-secret"
    git-token          = "git-token"
  }
}

resource_group_name         = "rg-architectonic"
key_vault_name              = "example-arch-vault"
backup_storage_account_name = "examplearchbackup"

# Remove this object to provision a new cluster.
existing_aks = {
  name                = "platform-aks"
  resource_group_name = "rg-platform"
}

dns = {
  zone                = "example.org"
  resource_group_name = "rg-dns"
  record              = "architecture"
  ingress_ipv4        = "192.0.2.10"
}

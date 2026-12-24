resource "azurerm_resource_group" "app" {
  name     = "rg-cri-app"
  location = "centralindia"
  tags = {
    project = "cri"
    env     = "dev"
  }
}

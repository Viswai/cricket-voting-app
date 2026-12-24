terraform {
  required_version = ">= 1.5"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
  backend "azurerm" {
    resource_group_name  = "rg-cri-tfstate"
    storage_account_name = "stcri19420"
    container_name       = "tfstate"
    key                  = "cri.tfstate"
    use_azuread_auth     = true
  }
}

provider "azurerm" {
  features {}
}

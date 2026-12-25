variable "location" {
  description = "The Azure region where resources will be deployed."
  type        = string
  default     = "Central India"
}
variable "project" {
  description = "The name of the project."
  type        = string
  default     = "cri"
}
variable "environment" {
  description = "The environment for the deployment (e.g., dev, staging, prod)."
  type        = string
  default     = "dev"
}
variable "acr_name" {
  description = "The name of the Azure Container Registry."
  type        = string
  default     = "acrcri19420"
}
variable "node_vm_size" {
  description = "The size of the virtual machine for the nodes."
  type        = string
  default     = "Standard_D2ads_v5"
}
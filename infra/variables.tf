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
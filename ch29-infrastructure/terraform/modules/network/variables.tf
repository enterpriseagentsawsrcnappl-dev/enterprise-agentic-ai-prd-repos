variable "name_prefix" {
  type        = string
  description = "Prefix for resource names and tags."
}

variable "vpc_cidr" {
  type        = string
  description = "CIDR block for the VPC."
}

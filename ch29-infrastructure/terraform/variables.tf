variable "aws_region" {
  type        = string
  description = "AWS region. Environments set their own value."
}

variable "environment" {
  type        = string
  description = "Environment name, for example dev or prod."
}

variable "vpc_cidr" {
  type    = string
  default = "10.40.0.0/16"
}

variable "name_prefix" {
  type    = string
  default = "eaip"
}

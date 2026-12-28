output "vpc_id" {
  description = "VPC for the dev environment."
  value       = module.network.vpc_id
}

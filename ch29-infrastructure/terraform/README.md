# Terraform architecture scaffold

This folder is an architecture scaffold, not a production-ready deployment. The first network module is intentionally minimal and must be expanded with multi-AZ private/public/data subnets, NAT or controlled egress, VPC endpoints, route tables, flow logs and security groups.

Before apply:
1. Configure remote state with encryption, locking and access controls.
2. Pin provider and module versions.
3. Add policy-as-code and security scanning.
4. Add at least two AZs and private data subnets.
5. Implement Aurora, Redis, S3, SQS, EventBridge, Cognito, ECS and optional EKS modules.
6. Run `terraform fmt`, `validate`, `plan` and security review.
7. Never commit state files or secrets.

# Compute module design (next implementation phase)

Implement separate ECS Fargate and EKS modules. ECS should be the default deployment target for stateless APIs and workers. EKS should be provisioned only for approved Kubernetes-specific workloads. Both paths must consume the same immutable container images and shared observability/security conventions.

Required resources to add after PRD approval:
- ECR repositories and image scanning.
- ECS cluster, task definitions, services, autoscaling and task IAM roles.
- Optional EKS cluster, managed node groups, IRSA/pod identity, network policy and cluster add-ons.
- ALB/API Gateway integration and WAF.
- Aurora PostgreSQL cluster with private subnets, security groups, KMS and backups.
- ElastiCache Redis.
- S3 buckets with encryption, versioning and lifecycle policies.
- SQS queues and DLQs; EventBridge bus; Step Functions state machines.
- Cognito user pool/client and callback configuration.
- Secrets Manager, KMS keys, CloudWatch log groups and alarms.

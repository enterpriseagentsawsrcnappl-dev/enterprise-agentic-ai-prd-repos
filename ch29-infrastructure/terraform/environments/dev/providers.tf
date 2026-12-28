provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "enterprise-agentic-ai"
      Environment = var.environment
      ManagedBy   = "Terraform"
    }
  }
}

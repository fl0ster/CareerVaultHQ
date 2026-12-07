# The managed service on AWS as a near-free serverless PoC (docs/managed-aws.md): Lambda, SQS,
# S3, CloudFront and Aurora Serverless v2 that pauses when nobody uses it. Works with
# Terraform and OpenTofu.
terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # The state holds no secrets of the app (they live in SSM, written with the AWS CLI), but
  # it is the only record of what exists: keep it safe. It holds the CloudFront origin header
  # (random_password.origin_verify), which only keeps callers from going around CloudFront.
  # Once more than one person applies, move it to an S3 backend (docs/managed-aws.md).
}

provider "aws" {
  region = var.region
  default_tags {
    tags = local.tags
  }
}

# CloudFront takes certificates from us-east-1 only (a custom domain).
provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"
  default_tags {
    tags = local.tags
  }
}

data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  name         = "${var.name}-${var.environment}"
  param_prefix = "/${var.name}/${var.environment}"
  account_id   = data.aws_caller_identity.current.account_id
  partition    = data.aws_partition.current.partition
  tags = {
    Project     = var.name
    Environment = var.environment
    ManagedBy   = "terraform"
  }
}

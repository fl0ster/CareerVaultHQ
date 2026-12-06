# Stage 1 of the managed service on AWS (docs/managed-aws.md): one Graviton host running the
# compose stack, with backups, alarms and a cost budget. Works with Terraform and OpenTofu.
terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # The state holds no secrets (they live in SSM, written with the AWS CLI), but it is the
  # only record of what exists: keep it safe. Once more than one person applies, move it to
  # an S3 backend (docs/managed-aws.md).
}

provider "aws" {
  region = var.region
  default_tags {
    tags = local.tags
  }
}

# Route 53 health checks report their metrics in us-east-1 only: the uptime alarm lives there.
provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"
  default_tags {
    tags = local.tags
  }
}

data "aws_caller_identity" "current" {}

locals {
  name         = "${var.name}-${var.environment}"
  param_prefix = "/${var.name}/${var.environment}"
  snapshot_tag = "${local.name}-daily"
  repo_root    = "${path.module}/../../.."
  tags = {
    Project     = var.name
    Environment = var.environment
    ManagedBy   = "terraform"
  }
}

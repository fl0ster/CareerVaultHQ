# The two Lambda images (deploy/aws/lambda.Dockerfile on top of CI's GHCR images), pushed by
# the deploy workflow. Only the newest few are kept: storage is billed per GB.

locals {
  repositories = {
    app     = "${local.name}-app"
    scraper = "${local.name}-scraper"
  }
}

resource "aws_ecr_repository" "main" {
  for_each             = local.repositories
  name                 = each.value
  image_tag_mutability = "MUTABLE" # the functions run :live
  force_delete         = false
}

resource "aws_ecr_lifecycle_policy" "main" {
  for_each   = aws_ecr_repository.main
  repository = each.value.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the newest 3 images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 3 }
      action       = { type = "expire" }
    }]
  })
}

# Lambda pulls the images with these permissions, for this account's functions only.
data "aws_iam_policy_document" "ecr_lambda_pull" {
  statement {
    actions = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
    condition {
      test     = "StringLike"
      variable = "aws:sourceArn"
      values   = ["arn:${local.partition}:lambda:${var.region}:${local.account_id}:function:${local.name}-*"]
    }
  }
}

resource "aws_ecr_repository_policy" "main" {
  for_each   = aws_ecr_repository.main
  repository = each.value.name
  policy     = data.aws_iam_policy_document.ecr_lambda_pull.json
}

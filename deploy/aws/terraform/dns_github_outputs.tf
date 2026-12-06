# --- DNS (optional) --------------------------------------------------------------------------

resource "aws_route53_record" "app" {
  count   = var.route53_zone_id == "" ? 0 : 1
  zone_id = var.route53_zone_id
  name    = var.domain
  type    = "A"
  ttl     = 300
  records = [aws_eip.app.public_ip]
}

# --- deploys from GitHub Actions (optional; .github/workflows/deploy-aws.yml) ---------------
# The workflow may only run pica-deploy on this one host, through SSM Run Command.

locals {
  github           = var.github_repository != ""
  github_oidc_host = "token.actions.githubusercontent.com"
  github_provider  = var.github_oidc_provider_arn != "" ? var.github_oidc_provider_arn : one(aws_iam_openid_connect_provider.github[*].arn)
}

resource "aws_iam_openid_connect_provider" "github" {
  count           = local.github && var.github_oidc_provider_arn == "" ? 1 : 0
  url             = "https://${local.github_oidc_host}"
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1", "1c58a3a8518e8759bf075b76b750d4f2df264fcd"]
}

data "aws_iam_policy_document" "github_assume" {
  count = local.github ? 1 : 0
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.github_provider]
    }
    condition {
      test     = "StringEquals"
      variable = "${local.github_oidc_host}:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "${local.github_oidc_host}:sub"
      values   = ["repo:${var.github_repository}:environment:${var.github_environment}"]
    }
  }
}

data "aws_iam_policy_document" "github_deploy" {
  count = local.github ? 1 : 0
  statement {
    actions = ["ssm:SendCommand"]
    resources = [
      aws_instance.app.arn,
      "arn:aws:ssm:${var.region}::document/AWS-RunShellScript",
    ]
  }
  statement {
    actions   = ["ssm:GetCommandInvocation", "ssm:ListCommandInvocations"]
    resources = ["*"]
  }
}

resource "aws_iam_role" "github_deploy" {
  count              = local.github ? 1 : 0
  name               = "${local.name}-github-deploy"
  assume_role_policy = data.aws_iam_policy_document.github_assume[0].json
}

resource "aws_iam_role_policy" "github_deploy" {
  count  = local.github ? 1 : 0
  name   = "${local.name}-github-deploy"
  role   = aws_iam_role.github_deploy[0].id
  policy = data.aws_iam_policy_document.github_deploy[0].json
}

# --- outputs -------------------------------------------------------------------------------

output "public_ip" {
  description = "Point the domain's A record here (unless route53_zone_id did it)."
  value       = aws_eip.app.public_ip
}

output "instance_id" {
  description = "For  aws ssm start-session --target <id>  and the deploy workflow's PICA_INSTANCE_ID."
  value       = aws_instance.app.id
}

output "bucket" {
  value = aws_s3_bucket.app.bucket
}

output "secrets_to_set" {
  description = "Create each with  aws ssm put-parameter --type SecureString --name <name> --value <value>  (docs/managed-aws.md)."
  value       = [for s in local.secret_names : "${local.param_prefix}/secrets/${s}"]
}

output "dashboard_url" {
  value = "https://${var.region}.console.aws.amazon.com/cloudwatch/home?region=${var.region}#dashboards:name=${aws_cloudwatch_dashboard.main.dashboard_name}"
}

output "github_deploy_role_arn" {
  description = "The deploy workflow's AWS_DEPLOY_ROLE_ARN (GitHub repository variable)."
  value       = one(aws_iam_role.github_deploy[*].arn)
}

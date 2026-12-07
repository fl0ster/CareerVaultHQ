output "url" {
  description = "Pica."
  value       = local.custom_domain ? "https://${var.domain}" : "https://${aws_cloudfront_distribution.app.domain_name}"
}

output "scraper_url" {
  description = "The scraper: its config page (sign in with the admin account) and the feed (/v1)."
  value       = aws_lambda_function_url.scraper.function_url
}

output "functions" {
  description = "Function names, for  aws lambda invoke  (docs/managed-aws.md)."
  value       = local.function_names
}

output "ecr_repositories" {
  description = "The deploy workflow's AWS_ECR_APP and AWS_ECR_SCRAPER (GitHub repository variables)."
  value       = { for key, repo in aws_ecr_repository.main : key => repo.repository_url }
}

output "database_endpoint" {
  value = aws_rds_cluster.main.endpoint
}

output "files_bucket" {
  value = aws_s3_bucket.files.bucket
}

output "secrets_to_set" {
  description = "Create each with  aws ssm put-parameter --type SecureString --name <name> --value <value>  (NONE leaves an optional one empty)."
  value = [
    "${local.ssm_paths.app}/OPENROUTER_API_KEY",
    "${local.ssm_paths.app}/APP_DB_PASSWORD",
    "${local.ssm_paths.app}/SIGNUP_INVITE_CODE",
    "${local.ssm_paths.app}/SENTRY_DSN",
    "${local.ssm_paths.shared}/SCRAPER_TOKEN",
    "${local.ssm_paths.scraper}/SCRAPER_OPENROUTER_API_KEY",
    "${local.ssm_paths.scraper}/SCRAPER_DB_PASSWORD",
  ]
}

output "github_deploy_role_arn" {
  description = "The deploy workflow's AWS_DEPLOY_ROLE_ARN (GitHub repository variable)."
  value       = one(aws_iam_role.github_deploy[*].arn)
}

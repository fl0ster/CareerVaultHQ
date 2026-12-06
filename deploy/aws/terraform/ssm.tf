# The host's configuration, read by pica-deploy into .env.
#
# config/: written here, so a change to a guardrail is  tofu apply  then a deploy.
# secrets/: NOT managed here. Terraform reads a parameter's value back into its state on every
#   refresh, so secrets are created with the AWS CLI instead (docs/managed-aws.md), and
#   pica-deploy refuses to start while one is missing:
#     OPENROUTER_API_KEY SCRAPER_OPENROUTER_API_KEY POSTGRES_PASSWORD APP_DB_PASSWORD
#     SCRAPER_ADMIN_TOKEN SIGNUP_INVITE_CODE SENTRY_DSN   (NONE leaves an optional one empty)

locals {
  config = {
    COMPOSE_PROJECT_NAME    = var.name
    COMPOSE_FILE            = "docker-compose.yml:docker-compose.managed.yml:deploy/aws/compose.aws.yml"
    COMPOSE_PROFILES        = "scraper"
    IMAGE                   = var.image
    SCRAPER_IMAGE           = var.scraper_image
    DOMAIN                  = var.domain
    LOG_GROUP               = aws_cloudwatch_log_group.app.name
    ALERTS_TOPIC_ARN        = aws_sns_topic.alerts.arn
    WORKERS                 = tostring(var.workers)
    SENTRY_ENVIRONMENT      = var.environment
    MAX_TENANTS             = tostring(var.max_tenants)
    LLM_MONTHLY_LIMIT_USD   = tostring(var.llm_monthly_limit_usd)
    EVALUATION_DAILY_CAP    = tostring(var.evaluation_daily_cap)
    EVALUATION_MAX_AGE_DAYS = tostring(var.evaluation_max_age_days)
  }
  secret_names = [
    "OPENROUTER_API_KEY", "SCRAPER_OPENROUTER_API_KEY", "POSTGRES_PASSWORD", "APP_DB_PASSWORD",
    "SCRAPER_ADMIN_TOKEN", "SIGNUP_INVITE_CODE", "SENTRY_DSN",
  ]
}

resource "aws_ssm_parameter" "config" {
  for_each = local.config
  name     = "${local.param_prefix}/config/${each.key}"
  type     = "String"
  value    = each.value
}

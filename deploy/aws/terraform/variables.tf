variable "region" {
  description = "AWS region of everything but a custom domain's certificate (us-east-1)."
  type        = string
  default     = "eu-central-1"
}

variable "name" {
  description = "Prefix of every resource name, and of the SSM parameters (/<name>/<environment>/...)."
  type        = string
  default     = "pica"
}

variable "environment" {
  description = "Environment name, also Sentry's environment."
  type        = string
  default     = "prod"
}

variable "alert_email" {
  description = "Where Lambda error alarms and budget alerts go (confirm the SNS e-mail)."
  type        = string
}

# --- optional: a domain of your own (else the CloudFront *.cloudfront.net name) ------------

variable "domain" {
  description = "Public host name, e.g. pica.example.com; empty: use the CloudFront domain."
  type        = string
  default     = ""
}

variable "route53_zone_id" {
  description = "Hosted zone of the domain: the certificate is validated and the alias record created there. Required with domain."
  type        = string
  default     = ""
}

# --- the database ------------------------------------------------------------------------------

variable "db_max_acu" {
  description = "Aurora Serverless v2 ceiling in ACUs (1 ACU ~ 2 GiB). It pauses at 0 when idle."
  type        = number
  default     = 2
}

variable "db_auto_pause_seconds" {
  description = "Idle time (no connections) before the database pauses; the minimum is 300."
  type        = number
  default     = 300
}

variable "db_allowed_cidrs" {
  description = "Who may reach the database's public endpoint (the Lambdas run outside the VPC, from AWS's own ranges). Narrow it if you can."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

# --- the functions ------------------------------------------------------------------------------

variable "worker_concurrency" {
  description = "Background jobs running at once (the SQS trigger's maximum concurrency, at least 2)."
  type        = number
  default     = 2
}

variable "scrape_schedule" {
  description = "How often the scraper makes a pass. Each pass wakes the database for a few minutes."
  type        = string
  default     = "rate(6 hours)"
}

variable "scrape_period_seconds" {
  description = "The same period in seconds, shown on the scraper's config page."
  type        = number
  default     = 21600
}

variable "image_tag" {
  description = "ECR tag the functions run; the deploy workflow pushes it and updates the functions."
  type        = string
  default     = "live"
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention of every function."
  type        = number
  default     = 7
}

# --- the cost guardrails (docs/managed-aws.md: "How the cost is bounded") ------------------

variable "max_tenants" {
  description = "Accounts the service accepts. With llm_monthly_limit_usd it bounds the LLM bill."
  type        = number
  default     = 25
}

variable "llm_monthly_limit_usd" {
  description = "Each account's monthly AI allowance in USD."
  type        = number
  default     = 3.5
}

variable "evaluation_daily_cap" {
  description = "Jobs scored automatically per account per day, newest first."
  type        = number
  default     = 150
}

variable "evaluation_max_age_days" {
  description = "Jobs older than this are never scored automatically."
  type        = number
  default     = 3
}

variable "monthly_budget_usd" {
  description = "AWS Budgets limit for the account (alerts at 80% actual and 100% forecast)."
  type        = number
  default     = 15
}

# --- optional: deploys from GitHub Actions (.github/workflows/deploy-aws.yml) ----------------

variable "github_repository" {
  description = "owner/name allowed to deploy through OIDC; empty: no deploy role."
  type        = string
  default     = ""
}

variable "github_environment" {
  description = "The GitHub environment the deploy job runs in (add required reviewers there)."
  type        = string
  default     = "production"
}

variable "github_oidc_provider_arn" {
  description = "An existing GitHub OIDC provider in the account; empty: one is created."
  type        = string
  default     = ""
}

variable "region" {
  description = "AWS region of everything but the uptime alarm (us-east-1)."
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

variable "domain" {
  description = "The public host name, e.g. app.example.com. Caddy gets its certificate; its A record must point at the Elastic IP."
  type        = string
}

variable "route53_zone_id" {
  description = "Hosted zone to create the A record in; empty: point the domain at the Elastic IP yourself."
  type        = string
  default     = ""
}

variable "alert_email" {
  description = "Where alarms, the weekly KPI digest and budget alerts go (confirm the two SNS e-mails)."
  type        = string
}

variable "instance_type" {
  description = "Graviton (arm64) instance type. t4g.medium (4 GiB) fits the stack for ~25 users."
  type        = string
  default     = "t4g.medium"
}

variable "cpu_credits" {
  description = "standard: throttle once burst credits run out (bounded cost, alarmed); unlimited: pay for the surplus."
  type        = string
  default     = "standard"

  validation {
    condition     = contains(["standard", "unlimited"], var.cpu_credits)
    error_message = "cpu_credits must be standard or unlimited."
  }
}

variable "data_volume_gb" {
  description = "The encrypted data volume: Docker, Postgres, uploads and generated CVs."
  type        = number
  default     = 30
}

variable "image" {
  description = "The app image (CI publishes ghcr.io/fl0ster/careervaulthq:main and :sha-<commit>)."
  type        = string
  default     = "ghcr.io/fl0ster/careervaulthq:main"
}

variable "scraper_image" {
  description = "The scraper image."
  type        = string
  default     = "ghcr.io/fl0ster/careervaulthq-scraper:main"
}

variable "compose_version" {
  description = "Docker Compose plugin release installed on the host (2.24.4 or later: compose.aws.yml uses !override)."
  type        = string
  default     = "v2.32.4"
}

variable "workers" {
  description = "RQ workers (each runs one job at a time)."
  type        = number
  default     = 3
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

variable "openrouter_key_limit_usd" {
  description = "The monthly limit set on the app's OpenRouter key; the spend alarm fires at 80% of it."
  type        = number
  default     = 90
}

variable "monthly_budget_usd" {
  description = "AWS Budgets limit for the account (alerts at 80% actual and 100% forecast)."
  type        = number
  default     = 60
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

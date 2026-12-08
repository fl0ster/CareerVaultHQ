variable "region" {
  description = "AWS region (Lightsail prices are about the same everywhere)."
  type        = string
  default     = "eu-central-1"
}

variable "name" {
  description = "Name of the Lightsail instance (and prefix of its static IP)."
  type        = string
  default     = "careervault-job-repository"
}

variable "bundle_id" {
  description = "Lightsail plan. nano_3_0: 512 MB, 2 vCPU burst, 20 GB, public IPv4, about $5/month. List them with: aws lightsail get-bundles --query 'bundles[?isActive].[bundleId,price,ramSizeInGb]'"
  type        = string
  default     = "nano_3_0"
}

variable "domain" {
  description = "Domain for HTTPS, with an A record pointing at the static IP (output static_ip). Empty: <ip>.sslip.io."
  type        = string
  default     = ""
}

variable "image" {
  description = "Job repository image (amd64 is published by CI)."
  type        = string
  default     = "ghcr.io/fl0ster/careervaulthq-job-repository:main"
}

variable "openrouter_api_key" {
  description = "OpenRouter key for enrichment (technologies, interview steps). Empty: enrichment answers 503."
  type        = string
  default     = ""
  sensitive   = true
}

variable "budget_email" {
  description = "Where the budget alerts go (80% of the monthly limit spent, or 100% forecast)."
  type        = string
}

variable "budget_limit_usd" {
  description = "Monthly Lightsail budget in USD, about twice the expected cost of the nano plan."
  type        = string
  default     = "10"
}

variable "ssh_cidrs" {
  description = "Addresses allowed to SSH in (key only). The Lightsail console's browser SSH always works."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

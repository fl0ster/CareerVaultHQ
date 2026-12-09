output "url" {
  description = "The job repository: JOB_REPOSITORY_URL for the app, SCRAPER_REPOSITORY_URL for the scraper."
  value       = "https://${local.domain}"
}

output "static_ip" {
  description = "Point your domain's A record here (when var.domain is set)."
  value       = aws_lightsail_static_ip.this.ip_address
}

output "read_token" {
  description = "JOB_REPOSITORY_TOKEN for each app install."
  value       = random_password.read_token.result
  sensitive   = true
}

output "ingest_token" {
  description = "SCRAPER_INGEST_TOKEN for the one scraper allowed to push."
  value       = random_password.ingest_token.result
  sensitive   = true
}

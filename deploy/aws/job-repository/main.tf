# The job repository on one Lightsail instance: the container plus Caddy for HTTPS, SQLite on
# the instance disk. The cheapest AWS setup with a public IPv4 (no load balancer, no RDS, no
# backups, no CloudWatch). See README.md.

terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0"
    }
    random = {
      source  = "hashicorp/random"
      version = ">= 3.6"
    }
  }
}

provider "aws" {
  region = var.region
}

# The app's read token and the scraper's ingest token (both end up in the Terraform state).
resource "random_password" "read_token" {
  length  = 40
  special = false
}

resource "random_password" "ingest_token" {
  length  = 40
  special = false
}

# Free while attached to the instance.
resource "aws_lightsail_static_ip" "this" {
  name = "${var.name}-ip"
}

locals {
  # Without a domain of your own: <ip-with-dashes>.sslip.io, a public DNS name that resolves
  # to the IP in it, which is enough for Caddy to get a Let's Encrypt certificate.
  domain = var.domain != "" ? var.domain : "${replace(aws_lightsail_static_ip.this.ip_address, ".", "-")}.sslip.io"
}

resource "aws_lightsail_instance" "this" {
  name              = var.name
  availability_zone = "${var.region}a"
  blueprint_id      = "ubuntu_24_04"
  bundle_id         = var.bundle_id
  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    domain             = local.domain
    image              = var.image
    read_token         = random_password.read_token.result
    ingest_token       = random_password.ingest_token.result
    openrouter_api_key = var.openrouter_api_key
  })

  lifecycle {
    # A changed user_data would replace the instance, and the database on its disk with it.
    # Change settings on the instance instead (README.md, "Changing settings").
    ignore_changes = [user_data]
  }
}

resource "aws_lightsail_static_ip_attachment" "this" {
  static_ip_name = aws_lightsail_static_ip.this.name
  instance_name  = aws_lightsail_instance.this.name
}

resource "aws_lightsail_instance_public_ports" "this" {
  instance_name = aws_lightsail_instance.this.name

  port_info {
    protocol  = "tcp"
    from_port = 80
    to_port   = 80
  }

  port_info {
    protocol  = "tcp"
    from_port = 443
    to_port   = 443
  }

  port_info {
    protocol          = "tcp"
    from_port         = 22
    to_port           = 22
    cidrs             = var.ssh_cidrs
    cidr_list_aliases = ["lightsail-connect"] # the browser SSH in the Lightsail console
  }
}

# Email alerts when this month's Lightsail spend is heading over the limit (budgets without
# actions are free). Filtered to Lightsail, so other spend on the account does not trigger it.
resource "aws_budgets_budget" "monthly" {
  name         = "${var.name}-monthly"
  budget_type  = "COST"
  limit_amount = var.budget_limit_usd
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_filter {
    name   = "Service"
    values = ["Amazon Lightsail"]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.budget_email]
  }
}

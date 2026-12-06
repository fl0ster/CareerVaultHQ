# Logs, alarms, the uptime check, the cost budget and the dashboard (docs/managed-aws.md:
# "Observability"). Every alarm e-mails var.alert_email; confirm both SNS subscriptions.

resource "aws_cloudwatch_log_group" "app" {
  name              = "/${var.name}/${var.environment}"
  retention_in_days = 14
}

resource "aws_sns_topic" "alerts" {
  name = "${local.name}-alerts"
}

resource "aws_sns_topic_subscription" "alerts_email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# The uptime alarm must live in us-east-1, and so must the topic it notifies.
resource "aws_sns_topic" "alerts_us_east_1" {
  provider = aws.us_east_1
  name     = "${local.name}-alerts"
}

resource "aws_sns_topic_subscription" "alerts_us_east_1_email" {
  provider  = aws.us_east_1
  topic_arn = aws_sns_topic.alerts_us_east_1.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# --- metrics from the logs ---------------------------------------------------------------

# Caddy's JSON access log (deploy/aws/Caddyfile).
resource "aws_cloudwatch_log_metric_filter" "http_5xx" {
  name           = "${local.name}-http-5xx"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "{ $.status >= 500 }"
  metric_transformation {
    name      = "Http5xx"
    namespace = "Pica"
    value     = "1"
    unit      = "Count"
  }
}

resource "aws_cloudwatch_log_metric_filter" "request_seconds" {
  name           = "${local.name}-request-seconds"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "{ $.duration >= 0 }"
  metric_transformation {
    name      = "RequestSeconds"
    namespace = "Pica"
    value     = "$.duration"
    unit      = "Seconds"
  }
}

# Python's log lines (ERROR:app.tasks...), uvicorn's (ERROR:    Exception in ASGI
# application), and browser errors (app/api/routes/client_errors.py).
resource "aws_cloudwatch_log_metric_filter" "errors" {
  name           = "${local.name}-error-lines"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "?\"ERROR:\" ?\"CRITICAL:\""
  metric_transformation {
    name      = "ErrorLines"
    namespace = "Pica"
    value     = "1"
    unit      = "Count"
  }
}

# --- alarms --------------------------------------------------------------------------------

locals {
  # name => alarm. Metrics in namespace Pica come from the log filters above, the host's
  # timers (deploy/aws/host) and the KPI snapshot (backend app/services/kpis.py).
  pica_alarms = {
    "http-5xx" = {
      description = "More than 5 server errors (5xx) in 5 minutes."
      metric      = "Http5xx", statistic = "Sum", period = 300, evaluations = 1, threshold = 5, operator = "GreaterThanThreshold"
    }
    "error-lines" = {
      description = "5 or more ERROR log lines in 5 minutes (API, workers or browsers): see Sentry."
      metric      = "ErrorLines", statistic = "Sum", period = 300, evaluations = 1, threshold = 5, operator = "GreaterThanOrEqualToThreshold"
    }
    "slow-requests" = {
      description = "Requests took over 2 s on average for 15 minutes."
      metric      = "RequestSeconds", statistic = "Average", period = 300, evaluations = 3, threshold = 2, operator = "GreaterThanThreshold"
    }
    "unhealthy-containers" = {
      description = "A container is down or unhealthy for 10 minutes (pica-watchdog)."
      metric      = "UnhealthyContainers", statistic = "Maximum", period = 300, evaluations = 2, threshold = 0, operator = "GreaterThanThreshold"
    }
    "queue-stuck" = {
      description = "The oldest waiting job has waited over 15 minutes (hourly KPI snapshot)."
      metric      = "OldestQueuedJobSeconds", statistic = "Maximum", period = 3600, evaluations = 1, threshold = 900, operator = "GreaterThanThreshold"
    }
    "failed-jobs" = {
      description = "More than 10 failed background jobs (hourly KPI snapshot)."
      metric      = "FailedJobs", statistic = "Maximum", period = 3600, evaluations = 1, threshold = 10, operator = "GreaterThanThreshold"
    }
    "llm-spend" = {
      description = "This month's AI spend passed 80% of the OpenRouter key's monthly limit."
      metric      = "LlmCostMonthUsd", statistic = "Maximum", period = 3600, evaluations = 1, threshold = 0.8 * var.openrouter_key_limit_usd, operator = "GreaterThanThreshold"
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "pica" {
  for_each            = local.pica_alarms
  alarm_name          = "${local.name}-${each.key}"
  alarm_description   = each.value.description
  namespace           = "Pica"
  metric_name         = each.value.metric
  statistic           = each.value.statistic
  period              = each.value.period
  evaluation_periods  = each.value.evaluations
  threshold           = each.value.threshold
  comparison_operator = each.value.operator
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

# pica-backup reports each night; 26 hours without a report means a missed backup.
resource "aws_cloudwatch_metric_alarm" "backup_missing" {
  alarm_name          = "${local.name}-backup-missing"
  alarm_description   = "No successful database backup for 26 hours (pica-backup)."
  namespace           = "Pica"
  metric_name         = "BackupSucceeded"
  statistic           = "Sum"
  period              = 3600
  evaluation_periods  = 26
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

locals {
  host_alarms = {
    "memory" = {
      description = "Memory use above 90% for 15 minutes."
      namespace   = "CWAgent", metric = "mem_used_percent", statistic = "Average", evaluations = 3, threshold = 90, operator = "GreaterThanThreshold"
    }
    "disk" = {
      description = "A disk (root or data volume) is over 80% full."
      namespace   = "CWAgent", metric = "disk_used_percent", statistic = "Maximum", evaluations = 1, threshold = 80, operator = "GreaterThanThreshold"
    }
    "cpu-credits" = {
      description = "CPU burst credits are nearly gone: the host is about to be throttled (or use cpu_credits = unlimited)."
      namespace   = "AWS/EC2", metric = "CPUCreditBalance", statistic = "Minimum", evaluations = 3, threshold = 20, operator = "LessThanThreshold"
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "host" {
  for_each            = local.host_alarms
  alarm_name          = "${local.name}-${each.key}"
  alarm_description   = each.value.description
  namespace           = each.value.namespace
  metric_name         = each.value.metric
  dimensions          = { InstanceId = aws_instance.app.id }
  statistic           = each.value.statistic
  period              = 300
  evaluation_periods  = each.value.evaluations
  threshold           = each.value.threshold
  comparison_operator = each.value.operator
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

# A failed host (AWS's side) is recovered onto new hardware, same volumes and address.
resource "aws_cloudwatch_metric_alarm" "recover" {
  alarm_name          = "${local.name}-host-failed"
  alarm_description   = "EC2's system status check failed: the instance is being recovered."
  namespace           = "AWS/EC2"
  metric_name         = "StatusCheckFailed_System"
  dimensions          = { InstanceId = aws_instance.app.id }
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 2
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  alarm_actions       = ["arn:aws:automate:${var.region}:ec2:recover", aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

# --- uptime --------------------------------------------------------------------------------

# Every 30 s from several regions: GET /api/health/ready answers 200 only when the database,
# Redis and at least one worker are up.
resource "aws_route53_health_check" "ready" {
  fqdn              = var.domain
  type              = "HTTPS"
  port              = 443
  resource_path     = "/api/health/ready"
  request_interval  = 30
  failure_threshold = 3
  tags              = { Name = "${local.name}-ready" }
}

resource "aws_cloudwatch_metric_alarm" "down" {
  provider            = aws.us_east_1
  alarm_name          = "${local.name}-down"
  alarm_description   = "${var.domain} has not been ready for 3 minutes."
  namespace           = "AWS/Route53"
  metric_name         = "HealthCheckStatus"
  dimensions          = { HealthCheckId = aws_route53_health_check.ready.id }
  statistic           = "Minimum"
  period              = 60
  evaluation_periods  = 3
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  alarm_actions       = [aws_sns_topic.alerts_us_east_1.arn]
  ok_actions          = [aws_sns_topic.alerts_us_east_1.arn]
}

# --- cost ----------------------------------------------------------------------------------

resource "aws_budgets_budget" "monthly" {
  name         = local.name
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.alert_email]
  }
}

# --- dashboard -----------------------------------------------------------------------------

locals {
  pica_metric = { for m in [
    "Accounts", "SignupSlotsLeft", "Signups24h", "Signups7d", "ActivatedPercent", "DailyActiveUsers",
    "WeeklyActiveUsers", "MonthlyActiveUsers", "StickinessPercent", "Week1RetentionPercent", "JobsScored24h",
    "CvsGenerated24h", "Applications24h", "LlmCost24hUsd", "LlmCostMonthUsd", "LlmCostPerActiveUserUsd",
    "TenantsAtDailyCap", "TenantsOutOfAllowance", "OpenRouterFailurePercent", "QueueDepth",
    "OldestQueuedJobSeconds", "FailedJobs", "Http5xx", "ErrorLines", "RequestSeconds", "UnhealthyContainers",
  ] : m => ["Pica", m] }

  widgets = [
    { title = "Accounts and sign-ups", metrics = ["Accounts", "SignupSlotsLeft", "Signups24h", "Signups7d"], stat = "Maximum", period = 3600 },
    { title = "Active users", metrics = ["DailyActiveUsers", "WeeklyActiveUsers", "MonthlyActiveUsers"], stat = "Maximum", period = 3600 },
    { title = "Activation and retention (%)", metrics = ["ActivatedPercent", "StickinessPercent", "Week1RetentionPercent"], stat = "Maximum", period = 3600 },
    { title = "Output, last 24 h", metrics = ["JobsScored24h", "CvsGenerated24h", "Applications24h"], stat = "Maximum", period = 3600 },
    { title = "AI spend ($)", metrics = ["LlmCostMonthUsd", "LlmCost24hUsd", "LlmCostPerActiveUserUsd"], stat = "Maximum", period = 3600 },
    { title = "Limits reached (accounts)", metrics = ["TenantsAtDailyCap", "TenantsOutOfAllowance"], stat = "Maximum", period = 3600 },
    { title = "Errors", metrics = ["Http5xx", "ErrorLines", "UnhealthyContainers"], stat = "Sum", period = 300 },
    { title = "Request time (s)", metrics = ["RequestSeconds"], stat = "Average", period = 300 },
    { title = "Queue", metrics = ["QueueDepth", "OldestQueuedJobSeconds", "FailedJobs"], stat = "Maximum", period = 3600 },
    { title = "OpenRouter failures (%)", metrics = ["OpenRouterFailurePercent"], stat = "Maximum", period = 3600 },
  ]
}

resource "aws_cloudwatch_dashboard" "main" {
  dashboard_name = local.name
  dashboard_body = jsonencode({
    widgets = concat(
      [for i, w in local.widgets : {
        type   = "metric"
        x      = (i % 3) * 8
        y      = floor(i / 3) * 6
        width  = 8
        height = 6
        properties = {
          title   = w.title
          region  = var.region
          view    = "timeSeries"
          stat    = w.stat
          period  = w.period
          metrics = [for m in w.metrics : local.pica_metric[m]]
        }
      }],
      [{
        type   = "metric"
        x      = 0
        y      = ceil(length(local.widgets) / 3) * 6
        width  = 24
        height = 6
        properties = {
          title  = "Host"
          region = var.region
          view   = "timeSeries"
          stat   = "Average"
          period = 300
          metrics = [
            ["AWS/EC2", "CPUUtilization", "InstanceId", aws_instance.app.id],
            ["AWS/EC2", "CPUCreditBalance", "InstanceId", aws_instance.app.id, { yAxis = "right" }],
            ["CWAgent", "mem_used_percent", "InstanceId", aws_instance.app.id],
            ["CWAgent", "disk_used_percent", "InstanceId", aws_instance.app.id],
          ]
        }
      }],
    )
  })
}

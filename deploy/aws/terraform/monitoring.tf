# Only what is free: an e-mail topic, a few alarms (10 are free) and a budget. Errors are
# also reported to Sentry when SENTRY_DSN is set (its free plan). Logs stay 7 days.

resource "aws_sns_topic" "alerts" {
  name = "${local.name}-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

locals {
  error_alarms = {
    api            = aws_lambda_function.app["api"].function_name
    worker         = aws_lambda_function.app["worker"].function_name
    "scraper-tick" = aws_lambda_function.scraper["tick"].function_name
  }
}

# A function that crashed or timed out (an HTTP 500 the app answered is not one).
resource "aws_cloudwatch_metric_alarm" "errors" {
  for_each            = local.error_alarms
  alarm_name          = "${each.value}-errors"
  alarm_description   = "${each.value} failed: see its log group /aws/lambda/${each.value}"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = each.value }
  statistic           = "Sum"
  period              = 3600
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}

# Messages the worker could not take three times.
resource "aws_cloudwatch_metric_alarm" "dead_jobs" {
  alarm_name          = "${local.name}-dead-jobs"
  alarm_description   = "SQS messages in ${aws_sqs_queue.jobs_dead.name}: the worker could not handle them"
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  dimensions          = { QueueName = aws_sqs_queue.jobs_dead.name }
  statistic           = "Maximum"
  period              = 3600
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}

resource "aws_budgets_budget" "monthly" {
  name         = "${local.name}-monthly"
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

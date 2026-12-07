# Five functions from two images. Each runs the image's own web server behind the Lambda Web
# Adapter (deploy/aws/lambda.Dockerfile); events that aren't HTTP requests reach the app as
# POST /_lambda/event.
#
#   api           the app (CloudFront -> Function URL)     app.main, LAMBDA_ROLE=api
#   worker        one background job per SQS message        app.lambda_jobs
#   admin         bootstrap, migrate, kpis, tenants         app.api.routes.lambda_events
#   scraper-api   the feed (/v1) and the config page (/)    careervault_scraper.api
#   scraper-tick  scrape passes on a schedule, run now      careervault_scraper.scheduler
#
# Plain settings are environment variables here; secrets are SSM SecureStrings that the
# operator writes with the AWS CLI (outputs.secrets_to_set) and the functions read at start.
# The image tag is the deploy workflow's business: Terraform creates the functions with
# :live and leaves the code alone afterwards.

locals {
  ssm_paths = {
    app     = "${local.param_prefix}/app"
    shared  = "${local.param_prefix}/shared"
    scraper = "${local.param_prefix}/scraper"
  }
  function_names = {
    api            = "${local.name}-api"
    worker         = "${local.name}-worker"
    admin          = "${local.name}-admin"
    "scraper-api"  = "${local.name}-scraper-api"
    "scraper-tick" = "${local.name}-scraper-tick"
  }
  function_arns = {
    for key, name in local.function_names : key => "arn:${local.partition}:lambda:${var.region}:${local.account_id}:function:${name}"
  }
  reads_ssm = {
    api            = ["app", "shared"]
    worker         = ["app", "shared"]
    admin          = ["app", "shared", "scraper"] # bootstrap sets both roles' passwords
    "scraper-api"  = ["scraper", "shared"]
    "scraper-tick" = ["scraper", "shared"]
  }

  # Everything on Lambda writes under /tmp only, and app.storage empties it after each use.
  app_env = {
    MULTITENANT                  = "true"
    DB_HOST                      = aws_rds_cluster.main.endpoint
    DATABASE_NULL_POOL           = "true"
    RUN_MIGRATIONS_ON_START      = "false"
    JOB_QUEUE_URL                = aws_sqs_queue.jobs.url
    WORKER_TIME_BUDGET_SECONDS   = "840"
    STORAGE_BUCKET               = aws_s3_bucket.files.bucket
    FILES_ROLE_ARN               = aws_iam_role.files.arn
    LATEX_UPLOAD_ROOT            = "/tmp/pica/latex_upload"
    LATEX_JOBS_ROOT              = "/tmp/pica/latex_jobs"
    CV_ROOT                      = "/tmp/pica/cv"
    CV_IMPORT_UPLOAD_ROOT        = "/tmp/pica/cv_import"
    CV_IMPORT_MAX_UPLOAD_BYTES   = "4194304" # a Function URL takes 6 MB, base64 included
    SCRAPER_URL                  = trimsuffix(aws_lambda_function_url.scraper.function_url, "/")
    MAX_TENANTS                  = tostring(var.max_tenants)
    LLM_MONTHLY_LIMIT_USD        = tostring(var.llm_monthly_limit_usd)
    EVALUATION_DAILY_CAP         = tostring(var.evaluation_daily_cap)
    EVALUATION_MAX_AGE_DAYS      = tostring(var.evaluation_max_age_days)
    SENTRY_ENVIRONMENT           = var.environment
    AWS_LWA_READINESS_CHECK_PATH = "/api/health"
    AWS_LWA_PORT                 = "8000"
  }
  app_functions = {
    api = {
      memory  = 1024
      timeout = 60 # CloudFront waits 60 s for the origin
      env = {
        LAMBDA_ROLE         = "api"
        ORIGIN_VERIFY       = random_password.origin_verify.result
        CLIENT_IP_HEADER    = "x-viewer-ip"
        AWS_LWA_INVOKE_MODE = "response_stream" # LaTeX progress (SSE) and file downloads
      }
    }
    worker = {
      memory  = 2048 # pdflatex, and CPU scales with memory
      timeout = 900
      env     = { LAMBDA_ROLE = "worker" }
    }
    admin = {
      memory  = 512
      timeout = 300
      env = {
        LAMBDA_ROLE       = "admin"
        MASTER_SECRET_ARN = aws_rds_cluster.main.master_user_secret[0].secret_arn
      }
    }
  }

  scraper_env = {
    DB_HOST                      = aws_rds_cluster.main.endpoint
    SCRAPER_DB_NULL_POOL         = "true"
    SCRAPER_SCHEDULER_ENABLED    = "false"
    SCRAPER_TICK_BUDGET_SECONDS  = "600"
    SCRAPER_TICK_PERIOD_SECONDS  = tostring(var.scrape_period_seconds)
    AWS_LWA_READINESS_CHECK_PATH = "/healthz"
    AWS_LWA_PORT                 = "8100"
  }
  scraper_functions = {
    api = {
      memory  = 512
      timeout = 60
      env = {
        SCRAPER_LAMBDA_ROLE   = "api"
        SCRAPER_TICK_FUNCTION = local.function_names["scraper-tick"]
      }
    }
    tick = {
      memory  = 1024
      timeout = 900
      env     = { SCRAPER_LAMBDA_ROLE = "tick" }
    }
  }
}

resource "random_password" "origin_verify" {
  length  = 40
  special = false
}

resource "aws_cloudwatch_log_group" "lambda" {
  for_each          = local.function_names
  name              = "/aws/lambda/${each.value}"
  retention_in_days = var.log_retention_days
}

# --- roles: each function its own, with only what it uses ------------------------------------

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "lambda" {
  for_each           = local.function_names
  name               = each.value
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "lambda" {
  for_each = local.function_names

  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.lambda[each.key].arn}:*"]
  }

  statement {
    sid     = "Settings"
    actions = ["ssm:GetParametersByPath", "ssm:GetParameters", "ssm:GetParameter"]
    resources = flatten([
      for path in local.reads_ssm[each.key] : [
        "arn:${local.partition}:ssm:${var.region}:${local.account_id}:parameter${local.ssm_paths[path]}",
        "arn:${local.partition}:ssm:${var.region}:${local.account_id}:parameter${local.ssm_paths[path]}/*",
      ]
    ])
  }

  # No S3 permissions at all: files only through the per-tenant role (files.tf).
  dynamic "statement" {
    for_each = contains(["api", "worker"], each.key) ? [1] : []
    content {
      sid       = "FilesAsTenant"
      actions   = ["sts:AssumeRole", "sts:TagSession"]
      resources = [aws_iam_role.files.arn]
    }
  }

  dynamic "statement" {
    for_each = contains(["api", "worker"], each.key) ? [1] : []
    content {
      sid       = "EnqueueJobs"
      actions   = ["sqs:SendMessage"]
      resources = [aws_sqs_queue.jobs.arn]
    }
  }

  dynamic "statement" {
    for_each = each.key == "worker" ? [1] : []
    content {
      sid       = "ReceiveJobs"
      actions   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:ChangeMessageVisibility"]
      resources = [aws_sqs_queue.jobs.arn]
    }
  }

  dynamic "statement" {
    for_each = each.key == "admin" ? [1] : []
    content {
      sid       = "MasterPassword"
      actions   = ["secretsmanager:GetSecretValue"]
      resources = [aws_rds_cluster.main.master_user_secret[0].secret_arn]
    }
  }

  dynamic "statement" {
    for_each = each.key == "scraper-api" ? [1] : []
    content {
      sid       = "RunNow"
      actions   = ["lambda:InvokeFunction"]
      resources = [local.function_arns["scraper-tick"]]
    }
  }
}

resource "aws_iam_role_policy" "lambda" {
  for_each = local.function_names
  name     = each.value
  role     = aws_iam_role.lambda[each.key].id
  policy   = data.aws_iam_policy_document.lambda[each.key].json
}

# --- the functions ----------------------------------------------------------------------------

resource "aws_lambda_function" "app" {
  for_each      = local.app_functions
  function_name = local.function_names[each.key]
  role          = aws_iam_role.lambda[each.key].arn
  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.main["app"].repository_url}:${var.image_tag}"
  architectures = ["arm64"]
  memory_size   = each.value.memory
  timeout       = each.value.timeout

  ephemeral_storage {
    size = 1024 # /tmp: a CV's LaTeX build, an upload
  }

  environment {
    variables = merge(local.app_env, each.value.env, {
      PICA_SSM_PATH = join(",", [for path in local.reads_ssm[each.key] : local.ssm_paths[path]])
    })
  }

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.lambda[each.key].name
  }

  depends_on = [aws_iam_role_policy.lambda]

  lifecycle {
    ignore_changes = [image_uri] # the deploy workflow updates the code
  }
}

resource "aws_lambda_function" "scraper" {
  for_each      = local.scraper_functions
  function_name = local.function_names["scraper-${each.key}"]
  role          = aws_iam_role.lambda["scraper-${each.key}"].arn
  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.main["scraper"].repository_url}:${var.image_tag}"
  architectures = ["arm64"]
  memory_size   = each.value.memory
  timeout       = each.value.timeout

  environment {
    variables = merge(local.scraper_env, each.value.env, {
      PICA_SSM_PATH = join(",", [for path in local.reads_ssm["scraper-${each.key}"] : local.ssm_paths[path]])
    })
  }

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.lambda["scraper-${each.key}"].name
  }

  depends_on = [aws_iam_role_policy.lambda]

  lifecycle {
    ignore_changes = [image_uri]
  }
}

# --- URLs: the app (behind CloudFront, which adds x-origin-verify) and the scraper ------------

resource "aws_lambda_function_url" "api" {
  function_name      = aws_lambda_function.app["api"].function_name
  authorization_type = "NONE" # the app refuses requests without CloudFront's header
  invoke_mode        = "RESPONSE_STREAM"
}

resource "aws_lambda_function_url" "scraper" {
  function_name      = aws_lambda_function.scraper["api"].function_name
  authorization_type = "NONE" # the feed wants SCRAPER_TOKEN, the config page an admin account
  invoke_mode        = "BUFFERED"
}

resource "aws_lambda_permission" "url" {
  for_each = {
    api     = aws_lambda_function.app["api"].function_name
    scraper = aws_lambda_function.scraper["api"].function_name
  }
  statement_id           = "FunctionUrlPublic"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = each.value
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "url_invoke" {
  for_each = {
    api     = aws_lambda_function.app["api"].function_name
    scraper = aws_lambda_function.scraper["api"].function_name
  }
  statement_id             = "FunctionUrlInvoke"
  action                   = "lambda:InvokeFunction"
  function_name            = each.value
  principal                = "*"
  invoked_via_function_url = true # only through the URL, never the Invoke API
}

# --- background jobs: SQS -> worker -------------------------------------------------------------

resource "aws_sqs_queue" "jobs_dead" {
  name                      = "${local.name}-jobs-dead"
  message_retention_seconds = 14 * 24 * 3600
  sqs_managed_sse_enabled   = true
}

resource "aws_sqs_queue" "jobs" {
  name                       = "${local.name}-jobs"
  visibility_timeout_seconds = 960 # longer than the worker's 900 s
  message_retention_seconds  = 4 * 24 * 3600
  sqs_managed_sse_enabled    = true
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.jobs_dead.arn
    maxReceiveCount     = 3
  })
}

resource "aws_lambda_event_source_mapping" "worker" {
  event_source_arn        = aws_sqs_queue.jobs.arn
  function_name           = aws_lambda_function.app["worker"].arn
  batch_size              = 1
  function_response_types = ["ReportBatchItemFailures"]

  scaling_config {
    maximum_concurrency = var.worker_concurrency
  }
}

# --- the scraper's schedule ---------------------------------------------------------------------

data "aws_iam_policy_document" "scheduler_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["scheduler.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account_id]
    }
  }
}

resource "aws_iam_role" "scheduler" {
  name               = "${local.name}-scheduler"
  assume_role_policy = data.aws_iam_policy_document.scheduler_assume.json
}

resource "aws_iam_role_policy" "scheduler" {
  name = "${local.name}-scheduler"
  role = aws_iam_role.scheduler.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "lambda:InvokeFunction", Resource = aws_lambda_function.scraper["tick"].arn }]
  })
}

resource "aws_scheduler_schedule" "scrape" {
  name                = "${local.name}-scrape"
  schedule_expression = var.scrape_schedule

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.scraper["tick"].arn
    role_arn = aws_iam_role.scheduler.arn
    input    = jsonencode({ action = "tick" })

    retry_policy {
      maximum_retry_attempts = 2
    }
  }
}

# A failed pass waits for the next one: no retries of an expensive invocation.
resource "aws_lambda_function_event_invoke_config" "tick" {
  function_name          = aws_lambda_function.scraper["tick"].function_name
  maximum_retry_attempts = 0
}

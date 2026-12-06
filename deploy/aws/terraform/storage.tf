# One private bucket: the files pica-deploy fetches (deploy/) and the nightly database dumps
# (pg/, kept 35 days). Plus daily snapshots of the data volume, kept 7 days.

resource "aws_s3_bucket" "app" {
  bucket = "${local.name}-${data.aws_caller_identity.current.account_id}"
}

resource "aws_s3_bucket_public_access_block" "app" {
  bucket                  = aws_s3_bucket.app.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "app" {
  bucket = aws_s3_bucket.app.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "app" {
  bucket = aws_s3_bucket.app.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "app" {
  bucket = aws_s3_bucket.app.id

  rule {
    id     = "database-dumps"
    status = "Enabled"
    filter {
      prefix = "pg/"
    }
    expiration {
      days = 35
    }
    noncurrent_version_expiration {
      noncurrent_days = 1
    }
  }

  rule {
    id     = "deploy-files"
    status = "Enabled"
    filter {
      prefix = "deploy/"
    }
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
  }

  rule {
    id     = "unfinished-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

# What pica-deploy needs from the repository: the compose files and what they mount, the host
# scripts and their timers. Applying again after a change in these uploads the new versions;
# the next deploy picks them up.
locals {
  app_files = merge(
    {
      for f in ["docker-compose.yml", "docker-compose.managed.yml", "deploy/aws/compose.aws.yml", "deploy/aws/Caddyfile", "scripts/postgres-init.sh"] :
      f => "${local.repo_root}/${f}"
    },
    { for f in fileset(local.repo_root, "sources/**") : f => "${local.repo_root}/${f}" },
  )
  host_dir = "${path.module}/../host"
}

resource "aws_s3_object" "app" {
  for_each = local.app_files
  bucket   = aws_s3_bucket.app.id
  key      = "deploy/app/${each.key}"
  source   = each.value
  etag     = filemd5(each.value)
}

resource "aws_s3_object" "host" {
  for_each = fileset(local.host_dir, "*.sh")
  bucket   = aws_s3_bucket.app.id
  key      = "deploy/host/${trimsuffix(each.value, ".sh")}"
  source   = "${local.host_dir}/${each.value}"
  etag     = filemd5("${local.host_dir}/${each.value}")
}

resource "aws_s3_object" "systemd" {
  for_each = fileset("${local.host_dir}/systemd", "*")
  bucket   = aws_s3_bucket.app.id
  key      = "deploy/systemd/${each.value}"
  source   = "${local.host_dir}/systemd/${each.value}"
  etag     = filemd5("${local.host_dir}/systemd/${each.value}")
}

# Daily snapshots of the data volume (uploads, generated CVs, Postgres's files), kept 7 days.
data "aws_iam_policy_document" "dlm_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["dlm.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "dlm" {
  name               = "${local.name}-snapshots"
  assume_role_policy = data.aws_iam_policy_document.dlm_assume.json
}

resource "aws_iam_role_policy_attachment" "dlm" {
  role       = aws_iam_role.dlm.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSDataLifecycleManagerServiceRole"
}

resource "aws_dlm_lifecycle_policy" "data" {
  description        = "${local.name}: daily snapshots of the data volume"
  execution_role_arn = aws_iam_role.dlm.arn
  state              = "ENABLED"

  policy_details {
    resource_types = ["VOLUME"]
    target_tags    = { Snapshot = local.snapshot_tag }

    schedule {
      name      = "daily"
      copy_tags = true

      create_rule {
        interval      = 24
        interval_unit = "HOURS"
        times         = ["03:00"]
      }

      retain_rule {
        count = 7
      }
    }
  }
}

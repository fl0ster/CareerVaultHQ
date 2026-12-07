# Uploaded and generated files: CVs, LaTeX builds and uploads, CV imports (app.storage).
#
# No tenant can ever read another's files. Every layer below holds on its own:
#   1. the app loads the file's row under row-level security first, so another tenant's id
#      is a 404 before storage is touched;
#   2. the app builds every key as <kind>/<current tenant>/..., from the signed-in tenant,
#      never from the request;
#   3. the functions have no S3 permissions. They assume the role "files" per tenant, with
#      the session tag tenant=<id>, and that role may only touch <kind>/${tenant tag}/*:
#      even a wrong key from a bug is refused by S3;
#   4. the bucket refuses to read or write objects for everyone but that role (the operator
#      included), and anything without TLS. It is private, encrypted, without ACLs;
#   5. no presigned or public URLs: downloads stream through the app after step 1, and
#      nothing stays on a function's /tmp.
# To empty the bucket (e.g. before destroying), first remove the statement
# "OnlyTheTenantRole" from its policy (docs/managed-aws.md).

locals {
  file_kinds = ["cv", "latex_upload", "latex_jobs", "cv_import"] # app.storage.ROOTS
}

resource "aws_s3_bucket" "files" {
  bucket = "${local.name}-files-${local.account_id}"
}

resource "aws_s3_bucket_public_access_block" "files" {
  bucket                  = aws_s3_bucket.files.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "files" {
  bucket = aws_s3_bucket.files.id
  rule {
    object_ownership = "BucketOwnerEnforced" # no ACLs
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "files" {
  bucket = aws_s3_bucket.files.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "files" {
  bucket = aws_s3_bucket.files.id

  rule {
    id     = "latex-uploads"
    status = "Enabled"
    filter {
      prefix = "latex_upload/"
    }
    expiration {
      days = 2
    }
  }

  rule {
    id     = "latex-builds"
    status = "Enabled"
    filter {
      prefix = "latex_jobs/"
    }
    expiration {
      days = 2
    }
  }

  rule {
    id     = "cv-imports" # deleted once parsed; this catches the rest
    status = "Enabled"
    filter {
      prefix = "cv_import/"
    }
    expiration {
      days = 1
    }
  }

  rule {
    id     = "unfinished-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

data "aws_iam_policy_document" "files_bucket" {
  statement {
    sid       = "TlsOnly"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.files.arn, "${aws_s3_bucket.files.arn}/*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }

  # Object contents only: listing (key names, no contents) stays with the account's admins,
  # since Terraform's own reads of the bucket need s3:ListBucket.
  statement {
    sid    = "OnlyTheTenantRole"
    effect = "Deny"
    actions = [
      "s3:GetObject*", "s3:PutObject*", "s3:DeleteObject*", "s3:RestoreObject",
      "s3:ListMultipartUploadParts",
    ]
    resources = ["${aws_s3_bucket.files.arn}/*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "ArnNotEquals"
      variable = "aws:PrincipalArn"
      values   = [aws_iam_role.files.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "files" {
  bucket     = aws_s3_bucket.files.id
  policy     = data.aws_iam_policy_document.files_bucket.json
  depends_on = [aws_s3_bucket_public_access_block.files]
}

# --- the role files are reached through, one tenant at a time ---------------------------------

data "aws_iam_policy_document" "files_assume" {
  statement {
    actions = ["sts:AssumeRole", "sts:TagSession"]
    principals {
      type        = "AWS"
      identifiers = [aws_iam_role.lambda["api"].arn, aws_iam_role.lambda["worker"].arn]
    }
    # A session must name its tenant, and carry no other tag.
    condition {
      test     = "StringLike"
      variable = "aws:RequestTag/tenant"
      values   = ["?*"]
    }
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "aws:TagKeys"
      values   = ["tenant"]
    }
  }
}

resource "aws_iam_role" "files" {
  name                 = "${local.name}-files"
  assume_role_policy   = data.aws_iam_policy_document.files_assume.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "files" {
  statement {
    sid       = "OwnTenantOnly"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = [for kind in local.file_kinds : "${aws_s3_bucket.files.arn}/${kind}/$${aws:PrincipalTag/tenant}/*"]
  }
}

resource "aws_iam_role_policy" "files" {
  name   = "${local.name}-files"
  role   = aws_iam_role.files.id
  policy = data.aws_iam_policy_document.files.json
}

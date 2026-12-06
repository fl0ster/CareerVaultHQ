# The host: Amazon Linux 2023 on Graviton, running the compose stack from deploy/aws. Its data
# (Docker, Postgres, uploads, CVs) lives on a separate encrypted volume that survives the
# instance: replacing the instance (a new AMI, a bigger type) keeps every account.

data "aws_ssm_parameter" "al2023_arm64" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64"
}

resource "aws_eip" "app" {
  domain = "vpc"
  tags   = { Name = local.name }
}

resource "aws_ebs_volume" "data" {
  availability_zone = aws_subnet.public.availability_zone
  size              = var.data_volume_gb
  type              = "gp3"
  encrypted         = true
  tags              = { Name = "${local.name}-data", Snapshot = local.snapshot_tag }

  lifecycle {
    prevent_destroy = true # every account's data: delete it by hand if you mean it
  }
}

resource "aws_instance" "app" {
  ami                         = nonsensitive(data.aws_ssm_parameter.al2023_arm64.value)
  instance_type               = var.instance_type
  subnet_id                   = aws_subnet.public.id
  vpc_security_group_ids      = [aws_security_group.app.id]
  associate_public_ip_address = true # until the Elastic IP is associated, for the first boot's downloads
  iam_instance_profile        = aws_iam_instance_profile.app.name

  user_data = templatefile("${path.module}/user-data.sh.tftpl", {
    region          = var.region
    bucket          = aws_s3_bucket.app.bucket
    param_prefix    = local.param_prefix
    eip             = aws_eip.app.public_ip
    volume_serial   = replace(aws_ebs_volume.data.id, "-", "")
    compose_version = var.compose_version
  })

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required" # IMDSv2 only
    http_put_response_hop_limit = 1          # containers can't reach the instance's credentials
  }

  maintenance_options {
    auto_recovery = "default"
  }

  credit_specification {
    cpu_credits = var.cpu_credits
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 20
    encrypted   = true
  }

  tags = { Name = local.name }

  lifecycle {
    # A newer AMI or bootstrap script must not replace the running host by surprise:
    # replace it on purpose with  tofu apply -replace=aws_instance.app
    ignore_changes = [ami, user_data]
  }

  depends_on = [aws_s3_object.app, aws_s3_object.host, aws_s3_object.systemd, aws_ssm_parameter.config]
}

resource "aws_volume_attachment" "data" {
  device_name = "/dev/sdf"
  volume_id   = aws_ebs_volume.data.id
  instance_id = aws_instance.app.id
}

resource "aws_eip_association" "app" {
  instance_id   = aws_instance.app.id
  allocation_id = aws_eip.app.id
}

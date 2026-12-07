# Aurora PostgreSQL 16, Serverless v2, scaling to 0 ACUs: after db_auto_pause_seconds without
# connections it pauses and bills only storage. The first request after a pause waits ~15 s
# while it resumes (the app's connect_timeout is 30 s). Two databases, created by the admin
# function's "bootstrap": careervault (the app, row-level security) and scraper, each owned by
# an ordinary role of its own. The master password is managed by RDS in Secrets Manager; only
# the admin function reads it.

data "aws_rds_engine_version" "postgres" {
  engine  = "aurora-postgresql"
  version = "16"
  latest  = true
}

resource "aws_db_subnet_group" "main" {
  name       = local.name
  subnet_ids = aws_subnet.public[*].id
}

resource "aws_rds_cluster_parameter_group" "main" {
  name        = local.name
  family      = "aurora-postgresql16"
  description = "${local.name}: TLS only"

  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }
}

resource "aws_rds_cluster" "main" {
  cluster_identifier              = local.name
  engine                          = "aurora-postgresql"
  engine_mode                     = "provisioned"
  engine_version                  = data.aws_rds_engine_version.postgres.version
  master_username                 = "pica_admin"
  manage_master_user_password     = true
  db_subnet_group_name            = aws_db_subnet_group.main.name
  vpc_security_group_ids          = [aws_security_group.db.id]
  db_cluster_parameter_group_name = aws_rds_cluster_parameter_group.main.name
  storage_encrypted               = true
  # Free up to the size of the database: no paid backups. Restore: point in time, 7 days back.
  backup_retention_period   = 7
  preferred_backup_window   = "02:00-03:00"
  copy_tags_to_snapshot     = true
  deletion_protection       = true
  skip_final_snapshot       = false
  final_snapshot_identifier = "${local.name}-final"

  serverlessv2_scaling_configuration {
    min_capacity             = 0
    max_capacity             = var.db_max_acu
    seconds_until_auto_pause = var.db_auto_pause_seconds
  }

  lifecycle {
    ignore_changes = [engine_version] # minor versions upgrade themselves
  }
}

resource "aws_rds_cluster_instance" "main" {
  identifier                   = "${local.name}-1"
  cluster_identifier           = aws_rds_cluster.main.id
  instance_class               = "db.serverless"
  engine                       = aws_rds_cluster.main.engine
  engine_version               = aws_rds_cluster.main.engine_version
  db_subnet_group_name         = aws_db_subnet_group.main.name
  publicly_accessible          = true
  auto_minor_version_upgrade   = true
  performance_insights_enabled = false
}

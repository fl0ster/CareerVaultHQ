#!/bin/bash
# Nightly: dump the database to S3 (kept 35 days by the bucket's lifecycle rule) and report
# success, which the "backup missing" alarm waits for. The data volume also gets daily EBS
# snapshots (DLM), which cover the uploaded files and generated CVs.
set -euo pipefail
. /etc/pica/bootstrap.env
cd /srv/pica/app
key="pg/careervault-$(date -u +%Y-%m-%dT%H%MZ).dump"
docker compose exec -T postgres pg_dump --username postgres --format custom careervault |
  aws s3 cp - "s3://$PICA_BUCKET/$key" --sse AES256 --only-show-errors
aws cloudwatch put-metric-data --region "$AWS_REGION" --namespace Pica \
  --metric-name BackupSucceeded --value 1 --unit Count
echo "Backed up to s3://$PICA_BUCKET/$key"

#!/bin/bash
# Every 5 minutes: count the service's containers that are not running, or running but
# unhealthy, and report it (the "unhealthy containers" alarm fires above 0).
set -euo pipefail
. /etc/pica/bootstrap.env
cd /srv/pica/app
# One JSON object per line (Compose 2.21+) or one array (older): flatten either.
bad=$(docker compose ps --all --format json |
  jq -s 'flatten | map(select(.State != "running" or .Health == "unhealthy")) | length')
aws cloudwatch put-metric-data --region "$AWS_REGION" --namespace Pica \
  --metric-name UnhealthyContainers --value "$bad" --unit Count

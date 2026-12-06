#!/bin/bash
# Hourly: push the launch KPIs (python -m app.services.kpis json: accounts, active users,
# AI spend, queue depth, ...) to CloudWatch, namespace Pica, for the dashboard and alarms.
set -euo pipefail
. /etc/pica/bootstrap.env
cd /srv/pica/app
data=$(docker compose exec -T careervaulthq python -m app.services.kpis json | tail -n 1)
aws cloudwatch put-metric-data --region "$AWS_REGION" --namespace Pica --metric-data "$data"

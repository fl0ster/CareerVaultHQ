#!/bin/bash
# Weekly: e-mail the KPI report (python -m app.services.kpis report) through the alerts topic.
set -euo pipefail
. /etc/pica/bootstrap.env
cd /srv/pica/app
set -a
. ./.env
set +a
report=$(docker compose exec -T careervaulthq python -m app.services.kpis report)
aws sns publish --region "$AWS_REGION" --topic-arn "$ALERTS_TOPIC_ARN" \
  --subject "Pica: weekly KPIs" --message "$report" >/dev/null

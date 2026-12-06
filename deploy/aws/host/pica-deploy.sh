#!/bin/bash
# Deploy the managed service: fetch the compose files and host scripts from S3, write .env from
# SSM Parameter Store, pull the images and restart what changed, then wait until every
# container is healthy. Run by the first boot and by the "Deploy to AWS" workflow (SSM Run
# Command). Safe to run again at any time.
#
# Parameters under $PICA_PARAM_PREFIX become .env entries named after their last path part:
# config/ (written by Terraform) and secrets/ (written with the AWS CLI, docs/managed-aws.md).
# NONE stands for "leave it empty", since SSM parameters can't be: SENTRY_DSN or
# SIGNUP_INVITE_CODE, for instance.
set -euo pipefail

REQUIRED_SECRETS="OPENROUTER_API_KEY SCRAPER_OPENROUTER_API_KEY POSTGRES_PASSWORD APP_DB_PASSWORD
SCRAPER_ADMIN_TOKEN SIGNUP_INVITE_CODE SENTRY_DSN"

# All in a function: bash reads it whole before running it, so replacing this very file
# below (the host scripts sync) can't change what runs.
main() {
  . /etc/pica/bootstrap.env
  app=/srv/pica/app # global: the EXIT trap reads it after main returns
  mkdir -p "$app"
  aws s3 sync "s3://$PICA_BUCKET/deploy/app/" "$app/" --delete --exclude ".env*" --only-show-errors
  install_host_files

  params=$(mktemp)
  trap 'rm -f "$params" "$app/.env.new"' EXIT
  aws ssm get-parameters-by-path --region "$AWS_REGION" --path "$PICA_PARAM_PREFIX" --recursive \
    --with-decryption --query 'Parameters[].[Name,Value]' --output text >"$params"

  local name value key missing=""
  declare -A seen=()
  {
    echo "# Written by pica-deploy from SSM $PICA_PARAM_PREFIX: change the parameters, not this file."
    echo "AWS_REGION='$AWS_REGION'"
    while IFS=$'\t' read -r name value; do
      key=${name##*/}
      seen[$key]=1
      case "$value" in
        NONE) value="" ;;
        *"'"*) echo "$name must not contain a single quote" >&2; exit 1 ;;
      esac
      printf "%s='%s'\n" "$key" "$value"
    done <"$params"
  } >"$app/.env.new"

  for key in $REQUIRED_SECRETS; do
    [ -n "${seen[$key]:-}" ] || missing="$missing $PICA_PARAM_PREFIX/secrets/$key"
  done
  if [ -n "$missing" ]; then
    echo "Create these SSM parameters first (docs/managed-aws.md, or NONE for an optional one):" >&2
    printf '  %s\n' $missing >&2
    exit 1
  fi
  install -m 600 "$app/.env.new" "$app/.env"

  cd "$app"
  docker compose pull --quiet
  docker compose up --detach --remove-orphans --wait --wait-timeout 300
  docker image prune --force >/dev/null
  docker compose ps --format 'table {{.Service}}\t{{.Image}}\t{{.Status}}'
}

# The other host scripts and their systemd timers, as the repository has them now.
install_host_files() {
  local tmp script
  tmp=$(mktemp -d)
  aws s3 sync "s3://$PICA_BUCKET/deploy/host/" "$tmp/bin/" --only-show-errors
  aws s3 sync "s3://$PICA_BUCKET/deploy/systemd/" "$tmp/systemd/" --only-show-errors
  for script in "$tmp"/bin/*; do
    install -m 755 "$script" "/usr/local/bin/$(basename "$script")"
  done
  install -m 644 "$tmp"/systemd/* /etc/systemd/system/
  rm -rf "$tmp"
  systemctl daemon-reload
  systemctl enable --now pica-backup.timer pica-metrics.timer pica-watchdog.timer pica-digest.timer
}

main "$@"
exit

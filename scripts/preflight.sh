#!/usr/bin/env bash
set -euo pipefail

if [[ -n "${AWS_ENDPOINT_URL:-}" ]]; then
  echo "Unset AWS_ENDPOINT_URL before validating or deploying real AWS" >&2
  exit 1
fi

profile="${AWS_PROFILE:-capstone-deployer}"
region="${AWS_REGION:-ap-southeast-1}"
engine_version="${DATABASE_ENGINE_VERSION:-16.14}"
instance_class="${DATABASE_INSTANCE_CLASS:-db.t4g.micro}"
deployment_config="CodeDeployDefault.ECSLinear10PercentEvery1Minutes"

for tool in aws gh; do
  command -v "$tool" >/dev/null || {
    printf '%s is required\n' "$tool" >&2
    exit 1
  }
done
[[ -x .venv/bin/cfn-lint ]] || {
  echo "Run uv sync --all-extras --frozen before preflight" >&2
  exit 1
}

identity="$(aws sts get-caller-identity --profile "$profile" \
  --query Arn --output text)"
[[ "$identity" == arn:*:iam::*:user/* ]] || {
  printf 'Expected a non-root IAM user; received %s\n' "$identity" >&2
  exit 1
}

scripts/verify-github.sh >/dev/null
.venv/bin/cfn-lint infrastructure/cloudformation/*.yaml
for template in bootstrap.yaml certificate.yaml; do
  aws cloudformation validate-template --profile "$profile" --region "$region" \
    --template-body "file://infrastructure/cloudformation/$template" >/dev/null
done
validation_template="$(mktemp "${TMPDIR:-/tmp}/portal-validation.XXXXXX.json")"
cleanup_validation_template() {
  rm -f "$validation_template"
}
trap cleanup_validation_template EXIT
.venv/bin/python scripts/render_validation_template.py \
  infrastructure/cloudformation/portal.yaml "$validation_template"
aws cloudformation validate-template --profile "$profile" --region "$region" \
  --template-body "file://$validation_template" >/dev/null
cleanup_validation_template
trap - EXIT

compatible="$(aws rds describe-orderable-db-instance-options \
  --profile "$profile" --region "$region" \
  --engine postgres --engine-version "$engine_version" \
  --db-instance-class "$instance_class" \
  --query 'length(OrderableDBInstanceOptions[?StorageType==`gp3` && MultiAZCapable==`true` && SupportsPerformanceInsights==`true`])' \
  --output text)"
(( compatible > 0 )) || {
  printf 'RDS PostgreSQL %s / %s / gp3 Multi-AZ is unavailable in %s\n' \
    "$engine_version" "$instance_class" "$region" >&2
  exit 1
}

if ! aws deploy get-deployment-config --profile "$profile" --region "$region" \
  --deployment-config-name "$deployment_config" >/dev/null; then
  cat >&2 <<'NOTICE'
CodeDeploy is not available to this AWS account in the selected region.
Enable/subscribe to the service for the account, then rerun this zero-resource
preflight. No infrastructure has been created by this script.
NOTICE
  exit 1
fi

command -v docker >/dev/null || {
  echo "docker is required for the reproducible image build" >&2
  exit 1
}
docker info >/dev/null

printf 'Preflight passed: identity=%s region=%s RDS=%s/%s CodeDeploy=available\n' \
  "$identity" "$region" "$engine_version" "$instance_class"

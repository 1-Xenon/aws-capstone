#!/usr/bin/env bash
set -euo pipefail

profile="${AWS_PROFILE:-capstone-deployer}"
region="${AWS_REGION:-ap-southeast-1}"
project="${PROJECT_NAME:-army-personnel-portal}"
bootstrap_stack="${project}-bootstrap"
certificate_stack="${project}-certificate"
main_stack="${project}-production"

if [[ "${CONFIRM_DESTROY:-NO}" != "YES" ]]; then
  echo "Set CONFIRM_DESTROY=YES to remove the portal and stop ongoing charges." >&2
  exit 2
fi

output() {
  aws cloudformation describe-stacks --profile "$profile" --region "$region" \
    --stack-name "$1" --query "Stacks[0].Outputs[?OutputKey=='$2'].OutputValue" \
    --output text
}

deployment_bucket="$(output "$bootstrap_stack" TemplateBucketName 2>/dev/null || true)"

if aws cloudformation describe-stacks --profile "$profile" --region "$region" \
  --stack-name "$main_stack" >/dev/null 2>&1; then
  database="$(output "$main_stack" DatabaseIdentifier)"
  load_balancer="$(output "$main_stack" LoadBalancerArn)"
  artifact_bucket="$(output "$main_stack" ArtifactBucketName)"
  audit_bucket="$(output "$main_stack" AuditBucketName)"

  aws rds modify-db-instance --profile "$profile" --region "$region" \
    --db-instance-identifier "$database" --no-deletion-protection \
    --apply-immediately >/dev/null
  aws rds wait db-instance-available --profile "$profile" --region "$region" \
    --db-instance-identifier "$database"
  aws elbv2 modify-load-balancer-attributes --profile "$profile" --region "$region" \
    --load-balancer-arn "$load_balancer" \
    --attributes Key=deletion_protection.enabled,Value=false >/dev/null

  aws cloudformation delete-stack --profile "$profile" --region "$region" \
    --stack-name "$main_stack"
  aws cloudformation wait stack-delete-complete --profile "$profile" --region "$region" \
    --stack-name "$main_stack"

  .venv/bin/python scripts/empty_versioned_bucket.py "$profile" "$region" "$artifact_bucket"
  .venv/bin/python scripts/empty_versioned_bucket.py "$profile" "$region" "$audit_bucket"
  aws s3api delete-bucket --profile "$profile" --region "$region" \
    --bucket "$artifact_bucket"
  aws s3api delete-bucket --profile "$profile" --region "$region" \
    --bucket "$audit_bucket"

  snapshots="$(aws rds describe-db-snapshots --profile "$profile" --region "$region" \
    --db-instance-identifier "$database" --snapshot-type manual \
    --query 'DBSnapshots[].DBSnapshotIdentifier' --output text || true)"
  for snapshot in $snapshots; do
    aws rds delete-db-snapshot --profile "$profile" --region "$region" \
      --db-snapshot-identifier "$snapshot" >/dev/null
    printf 'Deleted final snapshot %s\n' "$snapshot"
  done
fi

aws cloudformation delete-stack --profile "$profile" --region "$region" \
  --stack-name "$certificate_stack" 2>/dev/null || true
aws cloudformation wait stack-delete-complete --profile "$profile" --region "$region" \
  --stack-name "$certificate_stack" 2>/dev/null || true

# ECR is intentionally retained by CloudFormation against accidental deletion;
# explicit teardown removes it before deleting the bootstrap stack.
aws ecr delete-repository --profile "$profile" --region "$region" \
  --repository-name "$project" --force >/dev/null 2>&1 || true
if [[ -n "$deployment_bucket" && "$deployment_bucket" != "None" ]]; then
  .venv/bin/python scripts/empty_versioned_bucket.py "$profile" "$region" "$deployment_bucket"
fi
aws cloudformation delete-stack --profile "$profile" --region "$region" \
  --stack-name "$bootstrap_stack" 2>/dev/null || true
aws cloudformation wait stack-delete-complete --profile "$profile" --region "$region" \
  --stack-name "$bootstrap_stack" 2>/dev/null || true

printf 'Teardown completed. Check AWS Billing and Cost Explorer for unexpected residual resources.\n'

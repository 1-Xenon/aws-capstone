#!/usr/bin/env bash
set -euo pipefail

profile="${AWS_PROFILE:-capstone-deployer}"
region="${AWS_REGION:-ap-southeast-1}"
stack="${STACK_NAME:-army-personnel-portal-production}"
out="evidence/live/drift"
mkdir -p "$out"

security_group="$(aws cloudformation describe-stack-resource \
  --profile "$profile" --region "$region" --stack-name "$stack" \
  --logical-resource-id AlbSecurityGroup \
  --query StackResourceDetail.PhysicalResourceId --output text)"

cleanup() {
  aws ec2 revoke-security-group-ingress --profile "$profile" --region "$region" \
    --group-id "$security_group" --protocol tcp --port 9 --cidr 127.0.0.1/32 \
    >/dev/null 2>&1 || true
}
trap cleanup EXIT

aws ec2 authorize-security-group-ingress --profile "$profile" --region "$region" \
  --group-id "$security_group" --protocol tcp --port 9 --cidr 127.0.0.1/32 >/dev/null

drift_id="$(aws cloudformation detect-stack-drift --profile "$profile" --region "$region" \
  --stack-name "$stack" --query StackDriftDetectionId --output text)"
for _ in {1..60}; do
  status="$(aws cloudformation describe-stack-drift-detection-status \
    --profile "$profile" --region "$region" \
    --stack-drift-detection-id "$drift_id" \
    --query DetectionStatus --output text)"
  [[ "$status" == DETECTION_COMPLETE ]] && break
  [[ "$status" == DETECTION_FAILED ]] && exit 1
  sleep 5
done

aws cloudformation describe-stack-resource-drifts --profile "$profile" --region "$region" \
  --stack-name "$stack" --stack-resource-drift-status-filters MODIFIED DELETED \
  --output json > "$out/drift-result.json"
aws cloudformation describe-stack-resource-drifts --profile "$profile" --region "$region" \
  --stack-name "$stack" --stack-resource-drift-status-filters MODIFIED DELETED \
  --query 'StackResourceDrifts[*].[LogicalResourceId,ResourceType,StackResourceDriftStatus]' \
  --output table > "$out/drift-result.txt"

rg -q 'AlbSecurityGroup' "$out/drift-result.txt" || {
  echo "Expected AlbSecurityGroup drift was not detected" >&2
  exit 1
}

cleanup
trap - EXIT
printf 'Controlled drift detected, captured, and repaired. Evidence: %s\n' "$out"


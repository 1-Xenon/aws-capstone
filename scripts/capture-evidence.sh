#!/usr/bin/env bash
set -euo pipefail

profile="${AWS_PROFILE:-capstone-deployer}"
region="${AWS_REGION:-ap-southeast-1}"
stack="${STACK_NAME:-army-personnel-portal-production}"
pipeline="${PIPELINE_NAME:-army-personnel-portal-production}"
out="evidence/live"
mkdir -p "$out/stack" "$out/pipeline" "$out/monitoring"

AWS_PROFILE="$profile" AWS_REGION="$region" STACK_NAME="$stack" scripts/drift-test.sh
.venv/bin/python scripts/text_to_image.py \
  "$out/drift/drift-result.txt" "$out/drift/drift-result.png" \
  "CloudFormation drift detection · controlled test"

aws cloudformation describe-stacks --profile "$profile" --region "$region" \
  --stack-name "$stack" --output json > "$out/stack/describe-stack.json"
aws cloudformation list-stack-resources --profile "$profile" --region "$region" \
  --stack-name "$stack" --output table > "$out/stack/resources.txt"
.venv/bin/python scripts/text_to_image.py "$out/stack/resources.txt" \
  "$out/stack/resources.png" "CloudFormation resources"

aws codepipeline get-pipeline-state --profile "$profile" --region "$region" \
  --name "$pipeline" --output json > "$out/pipeline/state.json"
aws codepipeline get-pipeline-state --profile "$profile" --region "$region" \
  --name "$pipeline" \
  --query 'stageStates[*].[stageName,latestExecution.status]' --output table \
  > "$out/pipeline/state.txt"
.venv/bin/python scripts/text_to_image.py "$out/pipeline/state.txt" \
  "$out/pipeline/state.png" "CodePipeline seven-stage state"

bash scripts/verify-alarms.sh "$pipeline"
.venv/bin/python scripts/text_to_image.py "$out/post-deploy/alarms.json" \
  "$out/monitoring/alarms.png" "CloudWatch alarm verification"

printf 'Live evidence captured beneath %s. Review before teardown.\n' "$out"


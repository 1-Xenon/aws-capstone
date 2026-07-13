#!/usr/bin/env bash
set -euo pipefail

profile="${AWS_PROFILE:-capstone-deployer}"
region="${AWS_REGION:-ap-southeast-1}"
stack="${STACK_NAME:-army-personnel-portal-production}"
pipeline="${PIPELINE_NAME:-army-personnel-portal-production}"
out="evidence/live"
mkdir -p \
  "$out/stack" "$out/pipeline" "$out/deployment" \
  "$out/approval" "$out/monitoring"

output() {
  aws cloudformation describe-stacks --profile "$profile" --region "$region" \
    --stack-name "$stack" --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" \
    --output text
}

cluster="$(output EcsClusterName)"
service="$(output EcsServiceName)"
listener="$(output ProductionListenerArn)"
application="$(output CodeDeployApplicationName)"
deployment_group="$(output CodeDeployDeploymentGroupName)"
approval_topic="$(output ApprovalTopicArn)"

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
stage_count="$(aws codepipeline get-pipeline-state --profile "$profile" \
  --region "$region" --name "$pipeline" --query 'length(stageStates)' --output text)"
incomplete="$(aws codepipeline get-pipeline-state --profile "$profile" \
  --region "$region" --name "$pipeline" \
  --query 'length(stageStates[?latestExecution.status!=`Succeeded`])' --output text)"
(( stage_count == 7 && incomplete == 0 )) || {
  printf 'Expected seven successful stages; found stages=%s incomplete=%s\n' \
    "$stage_count" "$incomplete" >&2
  exit 1
}
.venv/bin/python scripts/text_to_image.py "$out/pipeline/state.txt" \
  "$out/pipeline/state.png" "CodePipeline seven-stage state"

deployment_id="$(aws deploy list-deployments --profile "$profile" --region "$region" \
  --application-name "$application" --deployment-group-name "$deployment_group" \
  --include-only-statuses Succeeded --query 'deployments[0]' --output text)"
[[ "$deployment_id" == d-* ]] || {
  echo "No successful CodeDeploy blue-green execution was found" >&2
  exit 1
}
aws deploy get-deployment --profile "$profile" --region "$region" \
  --deployment-id "$deployment_id" --output json \
  > "$out/deployment/blue-green.json"
aws deploy get-deployment --profile "$profile" --region "$region" \
  --deployment-id "$deployment_id" \
  --query 'deploymentInfo.[deploymentId,status,deploymentConfigName,createTime,completeTime]' \
  --output table > "$out/deployment/blue-green.txt"
.venv/bin/python scripts/text_to_image.py "$out/deployment/blue-green.txt" \
  "$out/deployment/blue-green.png" "CodeDeploy ECS blue-green deployment"

aws sns list-subscriptions-by-topic --profile "$profile" --region "$region" \
  --topic-arn "$approval_topic" --output json \
  > "$out/approval/sns-subscription.json"
confirmed="$(aws sns list-subscriptions-by-topic --profile "$profile" \
  --region "$region" --topic-arn "$approval_topic" \
  --query 'length(Subscriptions[?SubscriptionArn!=`PendingConfirmation`])' \
  --output text)"
(( confirmed > 0 )) || {
  echo "Approval SNS subscription is still PendingConfirmation" >&2
  exit 1
}

aws cloudtrail lookup-events --profile "$profile" --region "$region" \
  --lookup-attributes AttributeKey=EventName,AttributeValue=PutApprovalResult \
  --max-results 50 --output json > "$out/approval/approval-events.json"
.venv/bin/python - "$out/approval/approval-events.json" "$pipeline" \
  > "$out/approval/approval-events.txt" <<'PY'
import json
import sys

source, pipeline = sys.argv[1:]
events = json.load(open(source, encoding="utf-8"))["Events"]
matched = []
for event in events:
    detail = json.loads(event["CloudTrailEvent"])
    request = detail.get("requestParameters") or {}
    if detail.get("eventName") == "PutApprovalResult" and request.get("pipelineName") == pipeline:
        matched.append((event["EventTime"], event.get("Username", "unknown"), event["EventId"]))
if not matched:
    raise SystemExit(f"No PutApprovalResult event found for {pipeline}")
print("EVENT TIME | APPROVER | EVENT ID")
for row in matched:
    print(" | ".join(row))
PY
.venv/bin/python scripts/text_to_image.py "$out/approval/approval-events.txt" \
  "$out/approval/approval-events.png" "Production manual approval audit"

AWS_PROFILE="$profile" AWS_REGION="$region" \
  ECS_CLUSTER="$cluster" ECS_SERVICE="$service" \
  PRODUCTION_LISTENER_ARN="$listener" scripts/verify-deployment.sh
AWS_PROFILE="$profile" AWS_REGION="$region" \
  bash scripts/verify-alarms.sh "$pipeline"
.venv/bin/python scripts/text_to_image.py "$out/post-deploy/alarms.json" \
  "$out/monitoring/alarms.png" "CloudWatch alarm verification"
.venv/bin/python scripts/text_to_image.py "$out/post-deploy/target-health.json" \
  "$out/monitoring/target-health.png" "Production target health"

printf 'Live evidence captured beneath %s. Review before teardown.\n' "$out"

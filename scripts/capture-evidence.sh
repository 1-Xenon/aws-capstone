#!/usr/bin/env bash
set -euo pipefail

profile="${AWS_PROFILE:-capstone-deployer}"
region="${AWS_REGION:-ap-southeast-1}"
stack="${STACK_NAME:-army-personnel-portal-production}"
pipeline="${PIPELINE_NAME:-army-personnel-portal-production}"
out="evidence/live"
mkdir -p \
  "$out/stack" "$out/pipeline" "$out/deployment" \
  "$out/approval" "$out/monitoring" "$out/audit"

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
approval_email="$(output ApprovalEmailAddress)"
dashboard="$(output DashboardName)"
pipeline_audit_log_group="$(output PipelineAuditLogGroupName)"

AWS_PROFILE="$profile" AWS_REGION="$region" STACK_NAME="$stack" scripts/drift-test.sh
.venv/bin/python scripts/text_to_image.py \
  "$out/drift/drift-result.txt" "$out/drift/drift-result.png" \
  "CloudFormation drift detection · controlled test"
.venv/bin/python scripts/text_to_image.py \
  "$out/drift/post-repair.txt" "$out/drift/post-repair.png" \
  "CloudFormation drift repair · IN_SYNC"

aws cloudformation describe-stacks --profile "$profile" --region "$region" \
  --stack-name "$stack" --output json > "$out/stack/describe-stack.json"
stack_status="$(aws cloudformation describe-stacks --profile "$profile" \
  --region "$region" --stack-name "$stack" \
  --query 'Stacks[0].StackStatus' --output text)"
case "$stack_status" in
  CREATE_COMPLETE|UPDATE_COMPLETE) ;;
  *)
    printf 'Stack is not in a successful terminal state: %s\n' "$stack_status" >&2
    exit 1
    ;;
esac
printf 'STACK | STATUS\n%s | %s\n' "$stack" "$stack_status" \
  > "$out/stack/status.txt"
aws cloudformation list-stack-resources --profile "$profile" --region "$region" \
  --stack-name "$stack" --output table > "$out/stack/resources.txt"
.venv/bin/python scripts/text_to_image.py "$out/stack/status.txt" \
  "$out/stack/status.png" "CloudFormation successful terminal state"
.venv/bin/python scripts/text_to_image.py "$out/stack/resources.txt" \
  "$out/stack/resources.png" "CloudFormation resources"

aws codepipeline get-pipeline-state --profile "$profile" --region "$region" \
  --name "$pipeline" --output json > "$out/pipeline/state.json"
aws codepipeline get-pipeline-state --profile "$profile" --region "$region" \
  --name "$pipeline" \
  --query 'stageStates[*].[stageName,latestExecution.status]' --output table \
  > "$out/pipeline/state.txt"
pipeline_execution_id="$(.venv/bin/python scripts/validate_evidence.py \
  pipeline-state "$out/pipeline/state.json")"
aws codepipeline get-pipeline-execution --profile "$profile" --region "$region" \
  --pipeline-name "$pipeline" --pipeline-execution-id "$pipeline_execution_id" \
  --output json > "$out/pipeline/execution.json"
pipeline_status="$(aws codepipeline get-pipeline-execution --profile "$profile" \
  --region "$region" --pipeline-name "$pipeline" \
  --pipeline-execution-id "$pipeline_execution_id" \
  --query 'pipelineExecution.status' --output text)"
[[ "$pipeline_status" == Succeeded ]] || {
  printf 'Pipeline execution %s is %s, not Succeeded\n' \
    "$pipeline_execution_id" "$pipeline_status" >&2
  exit 1
}
aws codepipeline list-action-executions --profile "$profile" --region "$region" \
  --pipeline-name "$pipeline" \
  --filter "pipelineExecutionId=$pipeline_execution_id" --output json \
  > "$out/pipeline/action-executions.json"
deployment_id="$(.venv/bin/python scripts/validate_evidence.py pipeline-actions \
  "$out/pipeline/action-executions.json" "$out/pipeline/action-executions.txt")"
.venv/bin/python scripts/text_to_image.py "$out/pipeline/state.txt" \
  "$out/pipeline/state.png" "CodePipeline seven-stage state"
.venv/bin/python scripts/text_to_image.py "$out/pipeline/action-executions.txt" \
  "$out/pipeline/action-executions.png" "One successful seven-action execution"

aws deploy list-deployments --profile "$profile" --region "$region" \
  --application-name "$application" --deployment-group-name "$deployment_group" \
  --include-only-statuses Succeeded --output json \
  > "$out/deployment/succeeded-deployments.json"
.venv/bin/python - "$out/deployment/succeeded-deployments.json" "$deployment_id" <<'PY'
import json
import sys

deployments = json.load(open(sys.argv[1], encoding="utf-8"))["deployments"]
if sys.argv[2] not in deployments:
    raise SystemExit("Pipeline deployment is not a successful CodeDeploy execution")
PY
aws deploy get-deployment --profile "$profile" --region "$region" \
  --deployment-id "$deployment_id" --output json \
  > "$out/deployment/blue-green.json"
aws deploy get-deployment --profile "$profile" --region "$region" \
  --deployment-id "$deployment_id" \
  --query 'deploymentInfo.[deploymentId,status,deploymentConfigName,createTime,completeTime]' \
  --output table > "$out/deployment/blue-green.txt"
.venv/bin/python scripts/text_to_image.py "$out/deployment/blue-green.txt" \
  "$out/deployment/blue-green.png" "CodeDeploy ECS blue-green deployment"

aws logs filter-log-events --profile "$profile" --region "$region" \
  --log-group-name "$pipeline_audit_log_group" \
  --filter-pattern "\"$pipeline_execution_id\"" --output json \
  > "$out/audit/pipeline-events.json"
.venv/bin/python scripts/validate_evidence.py pipeline-audit \
  "$out/audit/pipeline-events.json" "$pipeline" "$pipeline_execution_id" \
  > "$out/audit/pipeline-events.txt"
.venv/bin/python scripts/text_to_image.py "$out/audit/pipeline-events.txt" \
  "$out/audit/pipeline-events.png" "CloudWatch audit of all seven pipeline actions"

aws sns list-subscriptions-by-topic --profile "$profile" --region "$region" \
  --topic-arn "$approval_topic" --output json \
  > "$out/approval/sns-subscription.json"
.venv/bin/python scripts/validate_evidence.py subscription \
  "$out/approval/sns-subscription.json" "$approval_email" \
  > "$out/approval/sns-subscription.txt"
.venv/bin/python scripts/text_to_image.py "$out/approval/sns-subscription.txt" \
  "$out/approval/sns-subscription.png" "Confirmed approval email subscription"

execution_start="$(aws codepipeline get-pipeline-execution --profile "$profile" \
  --region "$region" --pipeline-name "$pipeline" \
  --pipeline-execution-id "$pipeline_execution_id" \
  --query 'pipelineExecution.startTime' --output text)"
execution_end="$(aws codepipeline get-pipeline-execution --profile "$profile" \
  --region "$region" --pipeline-name "$pipeline" \
  --pipeline-execution-id "$pipeline_execution_id" \
  --query 'pipelineExecution.lastUpdateTime' --output text)"
aws cloudtrail lookup-events --profile "$profile" --region "$region" \
  --lookup-attributes AttributeKey=EventName,AttributeValue=PutApprovalResult \
  --start-time "$execution_start" --end-time "$execution_end" \
  --max-results 50 --output json > "$out/approval/approval-events.json"
.venv/bin/python scripts/validate_evidence.py approval \
  "$out/approval/approval-events.json" "$pipeline" \
  > "$out/approval/approval-events.txt"
.venv/bin/python scripts/text_to_image.py "$out/approval/approval-events.txt" \
  "$out/approval/approval-events.png" "Production manual approval audit"

aws cloudwatch get-dashboard --profile "$profile" --region "$region" \
  --dashboard-name "$dashboard" --output json \
  > "$out/monitoring/dashboard.json"
aws cloudwatch get-dashboard --profile "$profile" --region "$region" \
  --dashboard-name "$dashboard" --query DashboardBody --output text \
  > "$out/monitoring/dashboard-body.json"
.venv/bin/python -m json.tool "$out/monitoring/dashboard-body.json" \
  > "$out/monitoring/dashboard.txt"
.venv/bin/python scripts/text_to_image.py "$out/monitoring/dashboard.txt" \
  "$out/monitoring/dashboard.png" "Live CloudWatch operations dashboard"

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

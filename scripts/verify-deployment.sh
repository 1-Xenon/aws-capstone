#!/usr/bin/env bash
set -euo pipefail

cluster="${ECS_CLUSTER:?ECS_CLUSTER is required}"
service="${ECS_SERVICE:?ECS_SERVICE is required}"
listener="${PRODUCTION_LISTENER_ARN:?PRODUCTION_LISTENER_ARN is required}"
out="evidence/live/post-deploy"
mkdir -p "$out"

aws ecs wait services-stable --cluster "$cluster" --services "$service"
aws ecs describe-services --cluster "$cluster" --services "$service" \
  --output json > "$out/service.json"

desired="$(aws ecs describe-services --cluster "$cluster" --services "$service" \
  --query 'services[0].desiredCount' --output text)"
running="$(aws ecs describe-services --cluster "$cluster" --services "$service" \
  --query 'services[0].runningCount' --output text)"
failures="$(aws ecs describe-services --cluster "$cluster" --services "$service" \
  --query 'length(failures)' --output text)"
if (( failures > 0 || desired < 2 || running < desired )); then
  printf 'ECS service is not healthy: desired=%s running=%s failures=%s\n' \
    "$desired" "$running" "$failures" >&2
  exit 1
fi

aws elbv2 describe-listeners --listener-arns "$listener" \
  --output json > "$out/production-listener.json"
target_group="$(aws elbv2 describe-listeners --listener-arns "$listener" \
  --query "Listeners[0].DefaultActions[?Type=='forward'] | [0].TargetGroupArn" \
  --output text)"
if [[ -z "$target_group" || "$target_group" == "None" ]]; then
  target_group="$(aws elbv2 describe-listeners --listener-arns "$listener" \
    --query "reverse(sort_by(Listeners[0].DefaultActions[?Type=='forward'] | [0].ForwardConfig.TargetGroups,&Weight))[0].TargetGroupArn" \
    --output text)"
fi
[[ "$target_group" == arn:* ]] || {
  echo "Production listener has no active target group" >&2
  exit 1
}

aws elbv2 describe-target-health --target-group-arn "$target_group" \
  --output json > "$out/target-health.json"
registered="$(aws elbv2 describe-target-health --target-group-arn "$target_group" \
  --query 'length(TargetHealthDescriptions)' --output text)"
healthy="$(aws elbv2 describe-target-health --target-group-arn "$target_group" \
  --query "length(TargetHealthDescriptions[?TargetHealth.State=='healthy'])" \
  --output text)"
if (( registered < desired || healthy != registered )); then
  printf 'Production target health failed: desired=%s registered=%s healthy=%s\n' \
    "$desired" "$registered" "$healthy" >&2
  exit 1
fi

printf 'Verified stable ECS service and %s healthy production targets.\n' "$healthy"

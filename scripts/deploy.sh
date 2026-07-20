#!/usr/bin/env bash
set -euo pipefail

if [[ -n "${AWS_ENDPOINT_URL:-}" ]]; then
  echo "Unset AWS_ENDPOINT_URL before validating or deploying real AWS" >&2
  exit 1
fi

profile="${AWS_PROFILE:-capstone-deployer}"
region="${AWS_REGION:-ap-southeast-1}"
project="${PROJECT_NAME:-army-personnel-portal}"
domain="${DOMAIN_NAME:-personnel.xenon.build}"
zone_id="${CLOUDFLARE_ZONE_ID:-152cadf18d2360265584c5f506f3f533}"
approval_email="${APPROVAL_EMAIL:-nicholas.tanlh@gmail.com}"
bootstrap_stack="${project}-bootstrap"
certificate_stack="${project}-certificate"
main_stack="${project}-production"

if [[ "${CONFIRM_COSTS:-NO}" != "YES" ]]; then
  cat >&2 <<'NOTICE'
Deployment intentionally stopped before creating resources.
This architecture includes two NAT gateways, an ALB, two EC2 instances,
Multi-AZ RDS, CodeBuild and other billable services. Review docs/COSTS.md, then
rerun with CONFIRM_COSTS=YES only for the evidence window.
NOTICE
  exit 2
fi

for tool in aws curl gh; do
  command -v "$tool" >/dev/null || { echo "$tool is required" >&2; exit 1; }
done
scripts/preflight.sh
: "${CLOUDFLARE_API_TOKEN:?Set the zone-scoped Cloudflare token locally}"
: "${SAFETY_API_KEY:?Set a Safety API key locally for the pipeline security gate}"

account="$(aws sts get-caller-identity --profile "$profile" --query Account --output text)"
printf 'Deploying account=%s region=%s domain=%s\n' "$account" "$region" "$domain"

aws cloudformation deploy \
  --profile "$profile" --region "$region" \
  --stack-name "$bootstrap_stack" \
  --template-file infrastructure/cloudformation/bootstrap.yaml \
  --parameter-overrides "ProjectName=$project" \
  --no-fail-on-empty-changeset

output() {
  aws cloudformation describe-stacks --profile "$profile" --region "$region" \
    --stack-name "$1" --query "Stacks[0].Outputs[?OutputKey=='$2'].OutputValue" \
    --output text
}

repository_arn="$(output "$bootstrap_stack" EcrRepositoryArn)"
repository_uri="$(output "$bootstrap_stack" EcrRepositoryUri)"
connection_arn="$(output "$bootstrap_stack" SourceConnectionArn)"
deployment_bucket="$(output "$bootstrap_stack" TemplateBucketName)"
connection_status="$(aws codestar-connections get-connection --profile "$profile" \
  --region "$region" --connection-arn "$connection_arn" \
  --query Connection.ConnectionStatus --output text)"
if [[ "$connection_status" != "AVAILABLE" ]]; then
  printf 'GitHub connection is %s. Authorize it once in AWS Developer Tools, then rerun.\n' "$connection_status" >&2
  exit 3
fi

image_tag="bootstrap-$(git rev-parse --short=12 HEAD)"
image_uri="${repository_uri}:${image_tag}"
aws ecr get-login-password --profile "$profile" --region "$region" |
  docker login --username AWS --password-stdin "${repository_uri%/*}"
if ! aws ecr describe-images --profile "$profile" --region "$region" \
  --repository-name "$project" --image-ids "imageTag=$image_tag" >/dev/null 2>&1; then
  docker build --pull --tag "$image_uri" .
  docker push "$image_uri"
fi

# ACM is itself CloudFormation-managed. Start asynchronously so its generated
# validation CNAME can be placed in externally hosted Cloudflare DNS.
if ! aws cloudformation describe-stacks --profile "$profile" --region "$region" \
  --stack-name "$certificate_stack" >/dev/null 2>&1; then
  aws cloudformation create-stack --profile "$profile" --region "$region" \
    --stack-name "$certificate_stack" \
    --template-body file://infrastructure/cloudformation/certificate.yaml \
    --parameters "ParameterKey=DomainName,ParameterValue=$domain" >/dev/null
fi

certificate_arn=""
for _ in {1..60}; do
  certificate_arn="$(aws cloudformation describe-stack-resource --profile "$profile" \
    --region "$region" --stack-name "$certificate_stack" \
    --logical-resource-id PortalCertificate \
    --query StackResourceDetail.PhysicalResourceId --output text 2>/dev/null || true)"
  [[ "$certificate_arn" == arn:* ]] && break
  sleep 5
done
[[ "$certificate_arn" == arn:* ]] || { echo "ACM certificate ARN was not created" >&2; exit 1; }

validation_name=""
for _ in {1..60}; do
  validation_name="$(aws acm describe-certificate --profile "$profile" --region "$region" \
    --certificate-arn "$certificate_arn" \
    --query 'Certificate.DomainValidationOptions[0].ResourceRecord.Name' --output text)"
  validation_value="$(aws acm describe-certificate --profile "$profile" --region "$region" \
    --certificate-arn "$certificate_arn" \
    --query 'Certificate.DomainValidationOptions[0].ResourceRecord.Value' --output text)"
  [[ "$validation_name" != "None" ]] && break
  sleep 5
done
.venv/bin/python scripts/upsert_cloudflare_dns.py "$zone_id" CNAME "$validation_name" "$validation_value"
aws cloudformation wait stack-create-complete --profile "$profile" --region "$region" \
  --stack-name "$certificate_stack"
certificate_arn="$(output "$certificate_stack" CertificateArn)"

aws cloudformation deploy \
  --profile "$profile" --region "$region" \
  --stack-name "$main_stack" \
  --template-file infrastructure/cloudformation/portal.yaml \
  --s3-bucket "$deployment_bucket" \
  --s3-prefix "$project/cloudformation" \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides \
    "ProjectName=$project" \
    "DomainName=$domain" \
    "CertificateArn=$certificate_arn" \
    "ApprovalEmail=$approval_email" \
    "SourceConnectionArn=$connection_arn" \
    "EcrRepositoryArn=$repository_arn" \
    "EcrRepositoryUri=$repository_uri" \
    "InitialImageUri=$image_uri" \
    "SafetyApiKey=$SAFETY_API_KEY" \
  --no-fail-on-empty-changeset

alb_dns="$(output "$main_stack" LoadBalancerDnsName)"
.venv/bin/python scripts/upsert_cloudflare_dns.py "$zone_id" CNAME "$domain" "$alb_dns"

printf '\nDeployment created. Required human controls:\n'
printf '1. Confirm the SNS subscription sent to %s.\n' "$approval_email"
printf '2. Merge/push main and approve production only after reviewing evidence.\n'
printf '3. Capture evidence, then run scripts/teardown.sh to stop charges.\n'

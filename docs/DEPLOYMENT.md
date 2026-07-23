# Deployment and DNS Runbook

The owner requested zero AWS spend during the build. Do not run this procedure
until a short paid evidence window has been approved. The scripts make no
resources unless `CONFIRM_COSTS=YES` is explicit.

## Prerequisites

- AWS profile `capstone-deployer` resolves to the non-root deployment user;
- region `ap-southeast-1`;
- Docker Engine available and running;
- Python virtual environment prepared with `uv sync --all-extras --frozen`;
- GitHub repository is current and its `main` branch protected;
- Cloudflare token limited to `Zone / DNS / Edit` for `xenon.build`;
- Cloudflare zone ID `152cadf18d2360265584c5f506f3f533`;
- Safety API key for the dependency-scanning CI stage;
- approval inbox `nicholas.tanlh@gmail.com` accessible.

Verify identity without exposing secrets:

```bash
AWS_PROFILE=capstone-deployer aws sts get-caller-identity
```

The ARN must end in `user/capstone-deployer`, never `:root`.

## Local validation before costs

```bash
uv run black --check portal tests scripts
uv run flake8 portal tests scripts
uv run pytest
uv run bandit --recursive portal --severity-level high --confidence-level high
uv run cfn-lint infrastructure/cloudformation/*.yaml
# Requires a local Docker daemon; the protected GitHub gate runs this as well.
scripts/verify-container.sh
```

Do not proceed unless every command succeeds.

Run the account-aware, read-only preflight separately before opening a paid
evidence window:

```bash
unset AWS_ENDPOINT_URL
AWS_PROFILE=capstone-deployer scripts/preflight.sh
```

It validates the non-root identity, protected GitHub branch, Docker daemon,
CloudFormation syntax, regional RDS class/engine/storage combination, and
CodeDeploy service/config availability. Because the main YAML exceeds the
51,200-byte direct API limit, preflight renders temporary minified JSON that
omits only optional top-level `Description`; a unit test proves every Parameter,
Mapping, Resource and Output is identical before AWS `ValidateTemplate` accepts
it. The temporary file is deleted, and no create, deploy, update, or delete
operation is present. `scripts/deploy.sh` repeats preflight before its first
provisioning call. If CodeDeploy returns `SubscriptionRequiredException`, enable
that service for the AWS account/region and rerun; do not create partial
infrastructure.

## Set runtime secrets locally

Use hidden prompts so tokens do not enter shell history:

```bash
read -rsp 'Cloudflare token: ' CLOUDFLARE_API_TOKEN; echo
export CLOUDFLARE_API_TOKEN
read -rsp 'Safety API key: ' SAFETY_API_KEY; echo
export SAFETY_API_KEY
export AWS_PROFILE=capstone-deployer
```

## Provision

```bash
CONFIRM_COSTS=YES scripts/deploy.sh
```

The script performs these deterministic phases:

1. verifies AWS identity and cost acknowledgement;
2. deploys `bootstrap.yaml` for the immutable ECR repository, encrypted
   template-staging bucket, and GitHub connection;
3. stops until the GitHub owner authorizes that connection in AWS Developer
   Tools—this is a provider-required one-time human action;
4. builds and pushes the exact Git commit as a bootstrap image;
5. starts `certificate.yaml`, reads ACM’s validation CNAME, and upserts it in
   Cloudflare through the zone-scoped API;
6. uploads the main template through the encrypted staging bucket (required
   because it exceeds CloudFormation's 51,200-byte direct body limit), then
   deploys `portal.yaml` with IAM capability and secret-safe parameters;
7. upserts the DNS-only `personnel.xenon.build` CNAME to the ALB;
8. prints the remaining SNS confirmation and production approval actions.

No resource is created manually in the AWS Console.

## Complete required controls

1. Confirm the SNS subscription email. Until confirmed, approval notification
   delivery is not proven.
2. In Cognito, provision synthetic demonstration identities and assign exactly
   one `User`, `Officer`, or `Administrator` group. User and Officer identities
   receive a matching synthetic `custom:service_number`; Administrator uses a
   management identity with no personnel profile. For the capstone, never load
   real personnel data.
3. Merge a tested change to protected `main` and observe the automatic pipeline.
4. Review Build, security and integration reports.
5. An authorised Administrator approves the Stage 5
   `Approval/AdministratorApproval` action manually. This is the sole production
   approval; the subsequent CodeDeploy traffic shift proceeds automatically
   once the healthy green task set is ready.
6. Observe green target health, traffic shift, alarm checks, and Verify success.

## Capture submission evidence

```bash
scripts/capture-evidence.sh
```

Review every JSON, table, and PNG under `evidence/live`. The controlled drift
test opens unused ALB security-group port 9 to localhost, detects the drift, and
removes it under a cleanup trap. The ALB has no port-9 listener, so no new
application path is exposed.

Capture fails unless the stack is successfully complete; the dashboard is live;
all seven actions from one pipeline execution succeeded and appear in its
CloudWatch audit log; the CodeDeploy ID from that exact action succeeded; the
configured approval email is confirmed; CloudTrail contains the exact,
time-bounded `Approval/AdministratorApproval=Approved` request; the controlled drift
is repaired back to `IN_SYNC`; active production targets are healthy; and every
alarm has data and is not in `ALARM`.

Also retain:

- the SNS subscription confirmation;
- the manual approval email and CodePipeline approval event;
- the successful blue-green deployment state;
- the rendered portal pages using synthetic User and Officer accounts.

## Tear down immediately

```bash
CONFIRM_DESTROY=YES scripts/teardown.sh
unset CLOUDFLARE_API_TOKEN SAFETY_API_KEY
```

The script disables deliberate RDS/ALB deletion protection, deletes the main
stack, empties and explicitly deletes its versioned retained buckets, deletes
final demonstration snapshots, removes the retained ECR repository, and deletes
certificate/bootstrap stacks. DNS records are harmless and free but may be
removed in Cloudflare after review.

Finally check AWS Billing, Cost Explorer, RDS, EC2, VPC, ELB, NAT Gateways,
CodeBuild, CloudFormation, S3, ECR, and Secrets Manager for residual resources.

## Common failures

| Symptom | Cause / action |
|---|---|
| Script exits before provisioning | Set `CONFIRM_COSTS=YES` only after cost review |
| Preflight reports CodeDeploy subscription required | Enable CodeDeploy for this account/region, then rerun; no stack was created |
| Connection is `PENDING` | Authorize the generated GitHub connection once, rerun |
| ACM waits | Verify Cloudflare token scope/zone and ensure validation CNAME is DNS-only |
| ECS stack times out | Inspect task stopped reason, ECR image URI, DB secret access and `/ecs/...` logs |
| SNS email absent | Confirm subscription and spam filtering; check endpoint parameter |
| Security stage asks to authenticate | Verify Safety key secret and CodeBuild secret permission |
| Teardown cannot delete | Run the script, not raw stack deletion; it disables protection and empties retained data |

## CloudFormation deployment commands without wrapper

The wrapper is authoritative because it resolves dependency ordering and
packages the main template through S3. The small bootstrap and certificate
templates can use the direct validation API; the main template exceeds its
51,200-byte body limit and is validated locally with `cfn-lint` before the
wrapper uploads it:

```bash
aws cloudformation validate-template \
  --profile capstone-deployer --region ap-southeast-1 \
  --template-body file://infrastructure/cloudformation/bootstrap.yaml
aws cloudformation validate-template \
  --profile capstone-deployer --region ap-southeast-1 \
  --template-body file://infrastructure/cloudformation/certificate.yaml
uv run cfn-lint infrastructure/cloudformation/portal.yaml
```

Do not hand-create a replacement resource to work around a failed stack. Fix the
template or script, validate, and redeploy so drift remains meaningful.

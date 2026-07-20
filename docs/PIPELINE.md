# Seven-Stage CI/CD Pipeline

The `AWS::CodePipeline::Pipeline` is declared in CloudFormation. A GitHub
CodeConnections source automatically runs on every update to protected `main`.

| Order | Stage | Enforcement and evidence |
|---|---|---|
| 1 | Source | GitHub `1-Xenon/aws-capstone`, `main`, DetectChanges enabled |
| 2 | Build | Install locked dependencies; Black; Flake8; all pytest with 80% floor; Docker build; immutable ECR push |
| 3 | SecurityScan | Bandit HIGH/HIGH and Safety dependency scan; any non-zero exits fail |
| 4 | IntegrationTest | Moto isolation, Floci HTTP AWS contracts, and both BDD feature files |
| 5 | Approval | Manual action publishes to SNS email before production; no exception path |
| 6 | Deploy | CodeDeployToECS blue-green task set, authenticated test listener, linear traffic shift, alarm rollback |
| 7 | Verify | Wait for ECS stability; resolve the production listener's active target group; require at least two healthy database-backed `/health` targets; require at least three alarms, all with data and none in ALARM |

## Artifact flow

Build emits:

- `imageDetail.json` with the immutable ECR image URI;
- `taskdef.json`, sanitised from the running task definition with
  `<IMAGE1_NAME>` for CodePipeline substitution;
- `appspec.yaml` describing the `web:8080` target service;
- JUnit and Cobertura reports in CodeBuild report groups.

The image tag is the full source commit. Every run still rebuilds the container;
if an immutable image for that exact commit already exists, a retry reuses it
instead of attempting a forbidden retag/push.

Before a change can enter protected `main`, the repository Quality Gate also
builds this same Dockerfile, starts the image with an isolated database, waits
for its embedded health check, proves the process is non-root, and validates the
exact `/health` response. This detects packaging and startup defects without
creating AWS resources.

Security and integration stages preserve their JSON/text and JUnit evidence;
the integration artefact also includes the Floci service log. Its CodeBuild
environment is privileged solely to run the pinned emulator container.
The Verify stage preserves service, listener, target-health, and alarm JSON under
`evidence/live/post-deploy`. Final capture correlates all seven successful
actions to one execution, resolves its exact CodeDeploy ID, and requires all
seven action state events in the CloudWatch audit group.

## Zero downtime and rollback

CodeDeploy creates green tasks before production traffic moves. The 8443 test
listener is Cognito-authenticated. Traffic moves 10% per minute only after the
replacement target is healthy. Error, latency, and unhealthy-target alarms can
stop and roll back. Blue remains available for five minutes after success.
The Stage 5 CodePipeline action is the sole required human approval; after it is
granted, CodeDeploy proceeds when green is ready instead of entering an
undocumented second `READY_WAIT` approval.

## Secrets

The source contains no credentials. The RDS password is AWS-managed. The Safety
API key is a NoEcho deployment parameter stored in Secrets Manager and exposed
to only the security project as a `SECRETS_MANAGER` variable. Application
secrets are individual ECS secret fields, never plaintext environment values.

## Audit trail

- each CodeBuild project writes to its own 90-day CloudWatch log group;
- EventBridge records every pipeline, stage and action state change for 365 days;
- CloudTrail records management actions and S3 artifact data events with log
  validation and seven-year lifecycle retention;
- the manual approval email and CodePipeline event demonstrate the human gate.

## One-time human actions

AWS requires the GitHub connection owner to authorize the pending connection.
SNS requires the recipient to confirm their email subscription. The rubric
requires a person to approve production. The deployment script detects the
pending connection and refuses to pretend those actions were automated.

## Executable Floci pipeline

The full local stack creates the same seven stage names plus a notification
action before its manual approval. `scripts/run_floci_pipeline.py --approve`
starts and waits for a complete run while refusing non-local endpoints. Local
CodeBuild runs the real buildspec branches, pushes an immutable image into the
real Floci ECR registry, and preserves the approval notification through an
HTTP SNS collector. Ephemeral build containers reach the host Docker daemon
through a Compose-network-only socket proxy whose TCP port is not published.

Floci 1.5.33 does not pass pipeline input artifacts to CodeBuild, and its
pipeline CodeDeploy revision shape does not match its ECS deployment engine.
The local projects therefore use the same packaged S3 source and an inline
`AppSpecContent` adapter. CodeDeploy promotes the task-set control plane; a
local stop/start adapter then applies that exact ECR-backed task definition to
the real Docker-backed ECS service and rolls back on failure. Verification
requires the newest numeric `floci-N` ECR tag, primary task set, and running
service revision to match. Floci still does not perform a live blue/green
listener traffic shift. That limit and the production validation boundary are detailed in
[FLOCI_LOCAL.md](FLOCI_LOCAL.md).

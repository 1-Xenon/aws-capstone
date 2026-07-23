# Local AWS environment with Floci

This project uses `floci/floci:1.5.33-compat` to run the AWS-facing application,
delivery, and operations paths locally. The environment is provisioned by
`scripts/configure_floci.py`; nothing needs to be created manually in the
Floci console.

The local environment is a fidelity harness, not a claim that Docker is an AWS
VPC. Production remains defined by `infrastructure/cloudformation/portal.yaml`.
Local-only adapters are selected by Compose environment variables and by
`FLOCI_LOCAL_PIPELINE=true`; they do not change the production template or its
security defaults.

## Start and use it

Docker Engine and Compose v2 are required. The Floci and Floci UI containers
both receive `/var/run/docker.sock` because the emulator and UI inspect or
launch Docker-backed resources. A private, un-published `floci-docker-proxy`
forwards that socket only inside the Compose network because Floci cannot add a
socket mount to the ephemeral CodeBuild containers it creates.

```bash
docker compose -f compose.floci.yaml up --detach --build --wait
```

The clean bootstrap normally takes two to four minutes. Compose reports Floci
healthy only after its ready hook has created the stack, real database, real
ECS services, local identities, operations integrations, and delivery
pipeline.

| Endpoint | Purpose |
| --- | --- |
| `http://127.0.0.1:8081` | Authenticated portal front door; use this for application workflows |
| `http://127.0.0.1:8080/health` | Direct ECS task health; protected pages still reject missing identity |
| `http://127.0.0.1:8082/dashboard` | Local alarms, metrics, logs, notifications, pipeline, and audit boundary |
| `http://127.0.0.1:4500/console/aws` | Floci visual console |
| `http://127.0.0.1:4566` | AWS SDK/CLI endpoint |

The deterministic synthetic users are:

| Role | Username | Password | Service number |
| --- | --- | --- | --- |
| User | `alex@example.test` | `LocalUser123!` | `S1234567A` |
| Officer | `maya@example.test` | `LocalOfficer123!` | `O7654321B` |
| Administrator | `admin@example.test` | `LocalAdministrator123!` | `A0000001A` |

The gateway performs Cognito `USER_PASSWORD_AUTH`, validates Floci's RS256
access token, stores it in an opaque server-side session, and sends the portal
an ES256 ALB-equivalent identity header. The portal independently verifies
both signatures, issuer, client, token use, subject, and group. Negative tests
cover missing, malformed, expired, wrong-client, wrong-issuer, wrong-signer,
and mismatched-subject credentials.

Run the full local pipeline, including its approval notification and local-only
approval:

```bash
uv run python scripts/run_floci_pipeline.py --approve
```

The runner refuses non-loopback endpoints. `--approve` approves only the local
`AdministratorApproval` action and labels its summary as non-production. Without the
flag, the action remains waiting for manual approval in the Floci console.

The Administrator recovery control calls `CreateDBSnapshot` in production. Floci
1.5.33 does not implement that API, so the local profile instead writes an
explicitly labelled recovery-checkpoint document to the existing S3 evidence
bucket. The dashboard and audit log identify it as a Floci snapshot substitute;
it is not represented as an RDS snapshot.

Run the isolated IAM enforcement profile:

```bash
uv run python scripts/test_floci_iam.py --no-cov -q
```

This starts a separate emulator using `compose.floci.iam.yaml`, assumes a
restricted service role, proves its permitted S3 artifact operations, and
proves implicit and explicit denies. The default developer stack keeps IAM
enforcement off because Floci deliberately bypasses its `testing` root stand-in,
unknown access keys, unauthenticated requests, and unmapped actions.

Run every test against the long-running full stack:

```bash
FLOCI_ENDPOINT_URL=http://127.0.0.1:4566 \
FLOCI_AUTH_GATEWAY_URL=http://127.0.0.1:8081 \
FLOCI_PORTAL_URL=http://127.0.0.1:8080 \
FLOCI_OPERATIONS_URL=http://127.0.0.1:8082 \
uv run pytest
```

Use `scripts/test_floci.py` for a smaller disposable adapter-only emulator.
Tests without a Floci endpoint keep the Moto coverage and skip Floci-only
contracts.

## Project AWS service support matrix

`Implemented` means the project executes the required behavior against a Floci
API or data plane. `Substituted` means an explicit local component supplies the
project behavior. `Mocked` means useful control-plane state exists but Docker
does not reproduce the AWS data plane. `Boundary` means production validation
remains authoritative.

| AWS service or feature used by the project | Local classification | What is exercised locally | Remaining boundary |
| --- | --- | --- | --- |
| ACM | Mocked | Certificate request/describe APIs and ARN wiring | No local TLS termination or DNS validation |
| EC2/VPC | Mocked | VPC, subnets, routes, NAT, security groups, and instance metadata | Docker networking is transport; security groups/NACLs are not a firewall |
| EC2 Auto Scaling | Implemented control plane | Direct launch configuration/group APIs and reconciliation to mock instances | No real EC2 host capacity |
| Application Auto Scaling | Substituted | Alarm input scales a real shadow ECS service `1 -> 2 -> 1` | The Application Auto Scaling API and target tracking are unavailable |
| CloudFormation | Implemented plus inventoried placeholders | Production-shaped stack, supported providers, direct reconciliations, generated S3 inventory | Unsupported resource types receive synthetic physical IDs |
| CloudWatch Metrics/Alarms | Implemented | EMF/custom metrics, metric queries, alarm configuration and deterministic state transitions | Floci does not evaluate alarms from metric streams automatically |
| CloudWatch Logs | Implemented | ECS/RDS/CodeBuild/operations log groups, streams, writes, and filtering | Logs resource policy is synthetic |
| CloudWatch Dashboard | Substituted | `portal-ops` queries and combines live local metrics, alarms, logs, and pipeline state | Dashboard APIs are unavailable |
| CloudTrail | Substituted | Direct trail configuration and `IsLogging=true`; labelled evidence stored in S3 | Floci records zero live management events and writes no native trail files |
| CodeBuild | Implemented | Six Docker-backed projects run build, security, integration, notify, deploy, and verify buildspecs; the build reaches Docker through a private socket proxy | Pipeline-triggered builds do not consume CodePipeline input artifacts |
| CodeDeploy | Implemented control plane plus runtime adapter | ECS deployment group, successful `AppSpecContent` task-set promotion, and rollout of the exact ECR revision into the real ECS service | Floci does not scale task sets or shift real listener traffic; the local rollout briefly stops the old task before starting the replacement |
| CodePipeline | Implemented | Seven stages and eight actions, including notification, manual approval, deploy, and verify | Local source/deploy providers differ from production |
| CodeStar Connections | Substituted | S3 `local/source.zip` is the deterministic pipeline source | GitHub authorization, polling, and connection APIs are unavailable |
| Cognito | Implemented plus substituted UI | Pools, clients, users, groups, password auth, discovery, JWKS, and token verification | Hosted UI and user-pool domain operations are unavailable |
| ECR | Implemented | Direct repository API and immutable Docker image push to the real OCI registry | Scan configuration is stored; image scanning is not executed |
| ECS | Implemented | Real Docker-backed portal and scaling-probe services/tasks, logs, health, desired count, and task sets | Capacity-provider resources are not backed locally |
| ELBv2 | Mocked plus substituted auth | Load balancer/listener/target-group control plane; auth gateway supplies the application identity contract | No production HTTPS listener, ALB Cognito action, socket routing, or SG enforcement |
| EventBridge | Implemented plus substituted source | Rule/target delivery to SNS/HTTP and explicit pipeline/operations events | Floci does not automatically emit AWS CodePipeline state events |
| IAM and STS | Implemented test profile | Roles/policies, trust evaluation, assumed-role credentials, allowed and denied calls | Resource policies and several AWS IAM semantics remain outside emulator fidelity |
| RDS | Implemented with explicit recovery substitute | Real PostgreSQL 16 container, proxy endpoint, schema/seed, persistence, and `/health` query; Administrator recovery writes a labelled S3 checkpoint | `CreateDBSnapshot` is unavailable locally; production uses the real resource-scoped RDS API and still requires TLS/Multi-AZ/encryption |
| S3 | Implemented | Stack buckets, source archive, CodeBuild artifacts, inventory, and audit substitute evidence | Local bytes are not proof of AWS encryption/retention enforcement |
| Secrets Manager | Implemented | Application/runtime secrets and SDK contract operations | Values are deterministic local-only secrets |
| SNS | Implemented plus substituted email | Topics, publishes, confirmed HTTP subscriptions, approval/alarm/audit capture | No actual email inbox delivery |
| SSM Parameter Store | Implemented | ECS-optimised AMI parameter used by template bootstrap | The value is a synthetic AMI ID |

The project does not use Floci's other advertised services merely because they
appear in `/_floci/health`; only the services above are part of this project.

## CloudFormation placeholder inventory

Floci 1.5.33 assigns unsupported resources a `LogicalId-<8 hex>` physical ID.
The bootstrap detects that convention and deliberate `AWS::Floci::*Stub`
replacements automatically. It excludes Floci's known provider-backed EC2 route
ID exception, classifies every remaining placeholder, and writes:

```text
s3://<artifact-bucket>/local/evidence/floci-resource-inventory.json
```

The full stack currently contains 108 resources and 42 placeholders. Every
placeholder is acknowledged as one of: direct API substitute, application
substitute, local runtime substitute, topology-only, or hybrid substitute. The
integration test fails if an unacknowledged placeholder appears.

## Local delivery adaptations

Production keeps CodeStar Connections, the four production CodeBuild projects,
`CodeDeployToECS`, authenticated blue/green listeners, email notification, and
the single human approval.

Floci's pipeline adapter does not pass the input artifact to CodeBuild, so each
local project reads the same packaged S3 source. Floci's pipeline CodeDeploy
provider sends an S3 revision while its ECS deployment engine accepts inline
`AppSpecContent`; `floci-deploy.yml` bridges that mismatch. The local ECR branch
pushes the already-built portal image into Floci's real registry and verifies
the tag through ECR. Ephemeral builds access the host Docker daemon through the
Compose-network-only `floci-docker-proxy`; its TCP port is never published to
the host. After CodeDeploy promotes the new task set, the local deploy adapter
applies the same task definition to Floci's Docker-backed service with a
stop/start replacement and rollback. The Verify stage requires the service,
primary task set, and newest numeric `floci-N` ECR tag to match. These adapters
are enabled only by `FLOCI_LOCAL_PIPELINE=true` in locally created CodeBuild
projects.

## Operations and audit substitutes

`portal-ops` starts before Floci so it can confirm HTTP SNS subscriptions during
the ready hook. The Verify stage then:

1. checks the ECS service, primary CodeDeploy task set, newest ECR image,
   portal database health, and authentication gateway;
2. publishes and queries custom metrics;
3. writes and filters an operations log stream;
4. drives the scaling alarm and real shadow service out and back;
5. captures alarm/recovery notifications;
6. emits pipeline evidence through EventBridge to SNS/HTTP; and
7. stores a JSON audit record in S3 with `cloudtrail-substitute=true` and the
   explicit fact that native CloudTrail event/file counts are zero.

## Stop cleanly

Floci 1.5.33 can leave Docker-backed ECS task containers behind if the emulator
is stopped while their desired count is non-zero. Drain only this project's
services before Compose teardown:

```bash
uv run python scripts/drain_floci_ecs.py
docker compose -f compose.floci.yaml down --remove-orphans
```

The drain helper refuses non-local AWS endpoints. A subsequent bootstrap resets
both desired counts to one, so reruns are idempotent.

If the UI reports that it cannot reach the container runtime, verify Docker is
running and both socket mounts remain present in `compose.floci.yaml`. On an
SELinux host, the bind mount may require `:z` or
`--security-opt label=disable`.

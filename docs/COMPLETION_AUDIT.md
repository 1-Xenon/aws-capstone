# Specification Completion Audit

This is the authoritative completion ledger for `PROJECT_SPECIFICATIONS.MD`.
It deliberately distinguishes implementation from proof: a CloudFormation
resource is local implementation evidence, but only AWS API output from a real
run proves that it deployed and operated successfully.

## Status vocabulary

| Status | Meaning |
|---|---|
| **PROVEN — local** | The committed artefact was inspected directly and, where objectively testable, by an automated local gate. |
| **PROVEN — GitHub** | Current external repository state was queried and verified. |
| **PROVEN — AWS read-only** | An AWS API accepted the artefact without creating or changing a resource. |
| **READY — live proof required** | The implementation and capture automation exist, but no real AWS result is claimed. |
| **OWNER-DEFERRED** | The owner explicitly postponed a human-supplied item. |

## Stage 1 — design thinking

| Specification requirement | Authoritative evidence | Status |
|---|---|---|
| Empathy maps for User and Officer | `docs/design-thinking.md` sections 1–2; PDF pages 1–2 | **PROVEN — local** |
| Two personas with goals, pain points and scenarios | Alex Tan and Maya Lim persona sections; PDF pages 2–3 | **PROVEN — local** |
| Two human-centred POV statements | POV 1 and POV 2; PDF page 3 | **PROVEN — local** |
| Five derived HMW questions | Numbered HMW list; PDF page 3 | **PROVEN — local** |
| Three correctly formatted user stories with acceptance criteria | US-01 through US-03; PDF page 4 | **PROVEN — local** |
| UML use-case diagram for the three stories | Editable `use-case.puml`, SVG export and PDF page 5 | **PROVEN — local** |
| Leave sequence from soldier through system to database | Editable `leave-sequence.puml`, SVG export and PDF page 6 | **PROVEN — local** |
| PDF no longer than six pages | `scripts/verify-deliverables.sh` checks the committed six-page PDF | **PROVEN — local** |
| Submission cover identity metadata | Cover intentionally retains `[FULL NAME]`, `[STUDENT ID]`, `[COURSE]`, `[DATE]` at the owner's request | **OWNER-DEFERRED** |

## Stage 2 — infrastructure and IaC

| Specification requirement | Implementation and proof path | Status |
|---|---|---|
| Editable AWS architecture diagram | diagrams.net source plus SVG export, both parsed by the verifier | **PROVEN — local** |
| VPC, subnets, routes, NACLs and security groups | `portal.yaml` and 26 infrastructure contracts | **PROVEN — local** |
| ECS on EC2 with Auto Scaling | ECS capacity provider, minimum-two ASG and service tasks across two AZs | **PROVEN — local** |
| Private app and database tiers | No public task/database IPs; app NAT egress; isolated DB routes; SG-to-SG database access | **PROVEN — local** |
| Multi-AZ encrypted PostgreSQL | RDS Multi-AZ, gp3, encryption, managed secret, deletion protection and final snapshot policy | **PROVEN — local** |
| Least-privilege IAM in CloudFormation | Workload, instance, build, pipeline and CodeDeploy roles plus policy contract tests | **PROVEN — local** |
| Dashboard and CPU/error/latency alarms | Dashboard plus four alarms; application emits error/latency EMF metrics | **PROVEN — local** |
| Reliability, performance and cost controls | task/ASG scaling, health checks, t4g/gp3 selection, Spot mix, S3/ECR lifecycles | **PROVEN — local** |
| CloudFormation service accepts the complete main resource graph | preflight renders equivalent 51,053-byte JSON, preserving all Parameters/Mappings/Resources/Outputs, then calls `ValidateTemplate` | **PROVEN — AWS read-only** |
| Templates deploy successfully | `capture-evidence.sh` requires `CREATE_COMPLETE` or `UPDATE_COMPLETE` and renders stack evidence | **READY — live proof required** |
| Dashboard is live | capture requires `cloudwatch get-dashboard` and renders dashboard JSON | **READY — live proof required** |
| Controlled drift screenshot and repair | drift script requires `DRIFTED`, captures it, repairs, redetects and requires `IN_SYNC` | **READY — live proof required** |

## Stage 3 — TDD test suite

| Specification requirement | Authoritative evidence | Status |
|---|---|---|
| At least 15 tests | 147 collected tests | **PROVEN — local** |
| At least five unit tests | 79 unit tests | **PROVEN — local** |
| At least five integration tests with mocked AWS | 36 application/AWS integration tests; five required cases retain Moto and additional contracts use Floci with synthetic credentials | **PROVEN — local** |
| At least three BDD scenarios over two Stage 1 stories | Six scenarios across two Gherkin feature files | **PROVEN — local** |
| At least 80% application coverage | 86.07% branch-aware coverage; pytest fails below 80% | **PROVEN — local** |
| HTML coverage report under reports | `reports/coverage-html/index.html` | **PROVEN — local** |
| Black, Flake8 and pytest pre-commit hooks | `.pre-commit-config.yaml` plus repository Quality Gate | **PROVEN — local** |
| Tests before implementation | 23 explicit `test(RED)` commits precede their paired `GREEN` commits | **PROVEN — GitHub** |

## Stage 4 — seven-stage CI/CD

| Specification requirement | Implementation and proof path | Status |
|---|---|---|
| GitHub source and protected main | Strict required `Quality Gate`, admin enforcement, linear history, no force-push/delete | **PROVEN — GitHub** |
| Automatic push-to-main trigger | CodeConnections source uses `main` and `DetectChanges: true` | **PROVEN — local** |
| Build installs, lints and unit-tests | CodeBuild buildspec uses locked dependencies, Black, Flake8 and pytest | **PROVEN — local** |
| Production container is runnable and non-root | Required GitHub Quality Gate builds the Dockerfile, starts Gunicorn, waits for Docker health, proves UID 999 and checks exact `/health` JSON | **PROVEN — GitHub** |
| Bandit HIGH and Safety failure gates | Security buildspec runs both as failing commands; Safety key comes from Secrets Manager | **PROVEN — local** |
| Mocked integration and BDD stage | Dedicated CodeBuild project/buildspec runs Moto, pinned Floci HTTP contracts, and BDD with synthetic credentials | **PROVEN — local** |
| Manual approval with SNS before production | Stage 5 manual action publishes to the configured encrypted SNS topic | **PROVEN — local** |
| ECS blue/green zero-downtime deploy | two target groups/listeners, green health, linear shift, alarms and rollback | **PROVEN — local** |
| Post-deploy alarm and health verification | Verify requires stable ECS, at least two healthy active targets, DB-backed `/health`, and alarms with data | **PROVEN — local** |
| Secrets Manager and no hard-coded credentials | managed RDS secret, secret-field ECS injection, Safety secret and credential scan | **PROVEN — local** |
| All stage activity logged to CloudWatch | EventBridge sends pipeline/stage/action events to a 365-day log group | **PROVEN — local** |
| One real seven-stage execution | capture binds seven successful action states to one execution ID | **READY — live proof required** |
| One exact manual production approval | capture restricts CloudTrail to the execution window and exact `Approval/AdministratorApproval=Approved` request | **READY — live proof required** |
| One successful blue/green deployment | capture resolves the CodeDeploy ID from that exact pipeline action and verifies it succeeded | **READY — live proof required** |
| CloudWatch audit of all seven actions | capture requires one `SUCCEEDED` audit event per exact stage/action and execution ID | **READY — live proof required** |

## Current external blockers and prerequisites

No AWS resources were created during this audit. The read-only preflight
currently stops on CodeDeploy with `SubscriptionRequiredException` in account
`952409747341`, region `ap-southeast-1`. The account is on the AWS Free plan,
which exposes only selected services. Do not upgrade it or open a deployment
window without the owner's explicit cost decision.

The current WSL execution host still lacks a privileged Docker daemon, although
the required GitHub Quality Gate now proves the production image builds and
runs correctly at zero AWS cost. The eventual deployment host needs Docker.
Cloudflare and Safety tokens are intentionally absent from the current shell;
they must be entered through hidden prompts only for the live window. AWS also
requires three human actions that automation must not bypass: authorize the
GitHub connection, confirm the SNS email subscription, and approve Stage 5
after reviewing the reports.

## Commands that close the remaining proof gap

Run only after CodeDeploy access, Docker, runtime tokens and costs are approved:

```bash
AWS_PROFILE=capstone-deployer scripts/preflight.sh
CONFIRM_COSTS=YES scripts/deploy.sh
scripts/capture-evidence.sh
CONFIRM_DESTROY=YES scripts/teardown.sh
```

`capture-evidence.sh` exits non-zero unless the exact live requirements above
are proven. Review all JSON, text and PNG files under `evidence/live`, retain
the original approval email, and verify Billing/Cost Explorer after teardown.

Until those live rows change from **READY** to evidence-backed success, the
repository is implementation-complete but the full capstone demonstration is
not honestly complete.

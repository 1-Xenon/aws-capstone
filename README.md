# Army Personnel Portal

This repository implements the four-stage AWS DevOps capstone described in
`PROJECT_SPECIFICATIONS.MD`. It is designed as an Army-specific personnel
portal where authenticated personnel maintain profiles, submit leave requests,
and view assignment orders, while officers review leave with a complete audit
trail. A separate Administrator role operates the architecture management plane
without default access to personnel records.

## Delivery status

The project is being developed test-first. The Git history intentionally keeps
the red and green TDD commits required by the assessment. No AWS resources are
created merely by cloning or testing this repository.

The final repository contains:

- Stage 1 design-thinking artefacts and a six-page PDF;
- Stage 2 CloudFormation, architecture diagrams, monitoring, and drift tooling;
- Stage 3 unit, Moto and Floci AWS integration, and BDD tests with HTML coverage;
- Stage 4 CodePipeline/CodeBuild/CodeDeploy blue-green delivery automation;
- deployment, teardown, evidence, security, and operations runbooks.

See [the requirements traceability matrix](docs/REQUIREMENTS_TRACEABILITY.md)
for the authoritative map from each rubric item to its implementation and
verification evidence. The [specification completion audit](docs/COMPLETION_AUDIT.md)
records which items are proven locally, proven externally, or still require a
live AWS run.

> **Cost guardrail:** the infrastructure is not deployed during the local
> build. Follow `docs/DEPLOYMENT.md` only when AWS charges are acceptable, then
> run the teardown procedure immediately after evidence collection.

## Repository guide

| Area | Key artefacts |
|---|---|
| Stage 1 | `docs/stage1-design-thinking.pdf`, `docs/design-thinking.md`, `docs/diagrams/*.puml` |
| Stage 2 | `infrastructure/cloudformation/*.yaml`, `docs/diagrams/aws-architecture.drawio`, `docs/ARCHITECTURE.md` |
| Stage 3 | `tests/`, `features/`, `reports/coverage-html/index.html`, `reports/tdd/`, `.pre-commit-config.yaml` |
| Stage 4 | `buildspecs/`, `appspec.yaml`, `scripts/deploy.sh`, `docs/PIPELINE.md` |
| Operations | `docs/DEPLOYMENT.md`, `docs/OPERATIONS.md`, `docs/COSTS.md`, `evidence/README.md` |

## Verified local status

- 147 collected tests: 79 unit, 36 application/AWS integration, 26
  infrastructure contract, and 6 executable BDD scenarios; the full Floci run
  passes 146 with one isolated IAM-profile skip (the default no-emulator run
  passes 133 and skips 14 Floci contracts);
- 86.07% branch-aware application coverage with an enforced 80% floor;
- clean Black, Flake8, Bandit HIGH, and CloudFormation lint checks;
- exactly six pages in the Stage 1 PDF;
- valid diagrams.net XML, SVG exports, and PlantUML syntax;
- twenty-three explicit `RED` commits preceding their corresponding `GREEN`
  implementations, including the post-build deployment and security audit.
- a production-image build and non-root `/health` smoke test in the protected
  GitHub Quality Gate.
- AWS CloudFormation API validation of the complete oversized main-template
  resource graph without creating a stack or staging object.

Live AWS deployment is intentionally not claimed: the owner set a zero-dollar
build constraint and will open a short evidence window later. The deployment
scripts stop unless costs are explicitly confirmed.

## Local demonstration

Prerequisites are Python 3.12 and `uv`.

```bash
uv sync --all-extras --frozen
scripts/run-local.sh
```

Open `http://127.0.0.1:8080`. The demo uses only synthetic identities and data.
Switch roles with `/demo/login/User`, `/demo/login/Officer`, and
`/demo/login/Administrator`. Demo
authentication is disabled by default and forced off in the production task.

## Local AWS simulation with Floci

The repository pins `floci/floci:1.5.33-compat` and provisions the complete
local environment automatically. It runs a real Floci-managed PostgreSQL
container, real Docker-backed ECS portal and scaling services, Cognito-backed
local authentication, a seven-stage delivery pipeline, ECR registry, and
inspectable operations/audit substitutes.

Start Docker Engine with Compose v2, then run:

```bash
docker compose -f compose.floci.yaml up --detach --build --wait
```

Use these local endpoints:

- authenticated portal: `http://127.0.0.1:8081`;
- Floci UI: `http://127.0.0.1:4500/console/aws`;
- operations dashboard: `http://127.0.0.1:8082/dashboard`;
- AWS SDK endpoint: `http://127.0.0.1:4566`;
- direct database-backed ECS health: `http://127.0.0.1:8080/health`.

Sign in as `alex@example.test` / `LocalUser123!` for the User workflow or
`maya@example.test` / `LocalOfficer123!` for the Officer workflow. The scoped
Administrator control plane uses `admin@example.test` /
`LocalAdministrator123!`; it shows identity, delivery, compute, database,
alarm, and audit state and can start the pipeline, redeploy ECS, or create a
recovery snapshot. Run the full local pipeline with:

```bash
uv run python scripts/run_floci_pipeline.py --approve
```

Stress the real local frontend, portal, and database path and leave all
application alarms active for dashboard inspection:

```bash
uv run python scripts/stress_floci.py run --alarm all --requests 1000 --concurrency 64
uv run python scripts/stress_floci.py recover --alarm all
```

Run the isolated restricted-role IAM enforcement profile with:

```bash
uv run python scripts/test_floci_iam.py --no-cov -q
```

The Floci/UI containers mount `/var/run/docker.sock`, and a non-published
Compose-network proxy gives ephemeral local CodeBuild containers the Docker
access needed for ECR publication. These components can control the local
Docker daemon, so use the stack only on a trusted development host.

The ready hook creates a runtime inventory in the local S3 artifact bucket and
labels every synthetic CloudFormation resource instead of presenting it as a
working backing service. The verified support matrix, all local-only adapters,
test commands, limitations, UI socket troubleshooting, and safe shutdown
procedure are in [Local AWS environment with Floci](docs/FLOCI_LOCAL.md). The
tracked implementation objective and completion evidence are in
[Floci implementation goal](docs/FLOCI_IMPLEMENTATION_GOAL.md).

Drain Docker-backed ECS services before stopping Floci 1.5.33:

```bash
uv run python scripts/drain_floci_ecs.py
docker compose -f compose.floci.yaml down --remove-orphans
```

Production preflight and deployment fail fast while `AWS_ENDPOINT_URL` is set.

## Quality commands

```bash
uv run black --check portal tests scripts
uv run flake8 portal tests scripts
uv run pytest
uv run bandit --recursive portal --severity-level high --confidence-level high
uv run cfn-lint infrastructure/cloudformation/*.yaml
# Starts Floci, runs all tests (including emulator contracts), then stops it:
uv run python scripts/test_floci.py
# Starts a separate IAM-enforced Floci and proves allowed/denied role calls:
uv run python scripts/test_floci_iam.py --no-cov -q
# Runs the complete local seven-stage delivery pipeline:
uv run python scripts/run_floci_pipeline.py --approve
# On a host with Docker:
scripts/verify-container.sh
```

The full suite regenerates `reports/coverage-html/index.html` and fails below
80% coverage. See [TESTING.md](docs/TESTING.md) for test counts and traceability.

## Deployment summary

Deployment is opt-in and requires Docker, an AWS account with CodeDeploy
enabled in `ap-southeast-1`, the configured AWS profile, a scoped Cloudflare
token, and a Safety API key. A read-only preflight runs before provisioning and
fails without creating resources when a prerequisite is unavailable:

```bash
export AWS_PROFILE=capstone-deployer
unset AWS_ENDPOINT_URL
export CLOUDFLARE_API_TOKEN='set-locally-never-commit'
export SAFETY_API_KEY='set-locally-never-commit'
scripts/preflight.sh
CONFIRM_COSTS=YES scripts/deploy.sh
```

The script creates only CloudFormation-managed infrastructure, provisions ACM
validation and application CNAME records through the scoped Cloudflare API,
builds the bootstrap image, and stops for the required human controls. Follow
[DEPLOYMENT.md](docs/DEPLOYMENT.md), capture evidence, then tear down:

```bash
scripts/capture-evidence.sh
CONFIRM_DESTROY=YES scripts/teardown.sh
```

## Documentation

- [Architecture and Well-Architected decisions](docs/ARCHITECTURE.md)
- [Application design](docs/APPLICATION.md)
- [Security model and threat controls](docs/SECURITY.md)
- [Test strategy and TDD evidence](docs/TESTING.md)
- [Seven-stage CI/CD pipeline](docs/PIPELINE.md)
- [Deployment and DNS runbook](docs/DEPLOYMENT.md)
- [Operations, recovery, and drift](docs/OPERATIONS.md)
- [Cost controls](docs/COSTS.md)
- [Final submission checklist](docs/SUBMISSION_CHECKLIST.md)
- [Requirement-by-requirement completion audit](docs/COMPLETION_AUDIT.md)

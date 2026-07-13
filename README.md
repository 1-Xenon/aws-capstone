# Army Personnel Portal

This repository implements the four-stage AWS DevOps capstone described in
`PROJECT_SPECIFICATIONS.MD`. It is designed as an Army-specific personnel
portal where authenticated personnel maintain profiles, submit leave requests,
and view assignment orders, while officers review leave with a complete audit
trail.

## Delivery status

The project is being developed test-first. The Git history intentionally keeps
the red and green TDD commits required by the assessment. No AWS resources are
created merely by cloning or testing this repository.

The final repository contains:

- Stage 1 design-thinking artefacts and a six-page PDF;
- Stage 2 CloudFormation, architecture diagrams, monitoring, and drift tooling;
- Stage 3 unit, mocked-AWS integration, and BDD tests with HTML coverage;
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

- 68 tests: 24 unit, 14 application/AWS integration, 24 infrastructure
  contract, and 6 executable BDD scenarios (pytest classification overlaps
  where a scenario exercises a route);
- 84.15% branch-aware application coverage with an enforced 80% floor;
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
Switch roles with `/demo/login/User` and `/demo/login/Officer`. Demo
authentication is disabled by default and forced off in the production task.

## Quality commands

```bash
uv run black --check portal tests scripts
uv run flake8 portal tests scripts
uv run pytest
uv run bandit --recursive portal --severity-level high --confidence-level high
uv run cfn-lint infrastructure/cloudformation/*.yaml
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

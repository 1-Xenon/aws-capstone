# Requirements Traceability Matrix

This matrix prevents a passing test in one area from being treated as proof of
an unrelated rubric requirement. `Planned evidence` names the authoritative
artefact or command that must exist before the project is complete.

## Stage 1 — Design thinking

| Requirement | Planned evidence |
|---|---|
| Empathy maps for User and Officer | `docs/design-thinking.md`, pages 1–2 of `docs/stage1-design-thinking.pdf` |
| Two Army-specific personas | `docs/design-thinking.md`, pages 2–3 of the PDF |
| Two POV statements | `docs/design-thinking.md`, page 3 |
| Five HMW questions | `docs/design-thinking.md`, page 3 |
| Three correctly formed user stories and acceptance criteria | `docs/design-thinking.md`, page 4 |
| UML use-case diagram for top three stories | `docs/diagrams/use-case.puml`, page 5 of the PDF |
| Leave-request sequence diagram | `docs/diagrams/leave-sequence.puml`, page 6 of the PDF |
| Maximum six-page submission | `pdfinfo docs/stage1-design-thinking.pdf` or `scripts/verify-deliverables.sh` |

## Stage 2 — AWS and IaC

| Requirement | Planned evidence |
|---|---|
| Editable AWS architecture diagram | `docs/diagrams/aws-architecture.drawio` and exported SVG |
| VPC, multi-AZ subnets, route tables and NACLs | `portal.yaml`, `cfn-lint`, contract tests, and read-only AWS `ValidateTemplate` via preflight |
| ALB, ECS on EC2 capacity provider and Auto Scaling group | CloudFormation resources and template contract tests |
| Private application and database tiers | routing and security-group assertions in `tests/infrastructure/` |
| Multi-AZ PostgreSQL RDS | `AWS::RDS::DBInstance.MultiAZ: true` and contract test |
| Least-privilege IAM roles and policies | named task, build, pipeline, CodeDeploy and instance roles; `cfn-lint` and policy review |
| CloudWatch dashboard and CPU/error/latency alarms | dashboard plus three `AWS::CloudWatch::Alarm` resources |
| S3 lifecycle controls | audit/artifact bucket lifecycle rules |
| Drift test and evidence | `scripts/drift-test.sh` proves `DRIFTED` then repaired `IN_SYNC`; `scripts/capture-evidence.sh`, `evidence/README.md` |
| Well-Architected rationale | `docs/ARCHITECTURE.md` |

## Stage 3 — TDD

| Requirement | Planned evidence |
|---|---|
| At least five unit tests | `tests/unit/` and `pytest --collect-only` |
| At least five mocked-AWS integration tests | Five `test_aws_adapters.py` cases remain under `moto`; separate Floci contracts prove HTTP compatibility |
| At least three BDD scenarios over two user stories | `features/*.feature`, `tests/bdd/` |
| At least 15 tests total | `scripts/verify-deliverables.sh` and JUnit report |
| At least 80% application coverage | `pytest --cov-fail-under=80`, `reports/coverage-html/index.html` |
| TDD history | Git commits containing `(RED)` before their corresponding `(GREEN)` commits |
| Black, Flake8 and pytest pre-commit checks | `.pre-commit-config.yaml` |

## Stage 4 — CI/CD

| Requirement | Planned evidence |
|---|---|
| GitHub source and protected main | GitHub repository settings plus `scripts/verify-github.sh` |
| Automatic main-branch trigger | CodeConnections source action with change detection enabled |
| Install, lint, unit test build | `buildspecs/build.yml` |
| Bandit HIGH fails pipeline and Safety scan runs | `buildspecs/security.yml` |
| Mocked and emulated integration tests | `buildspecs/integration.yml`, `compose.floci.yaml`, and `test_floci_aws_adapters.py` |
| Coverage threshold enforced | pytest command in buildspec and project configuration |
| SNS manual approval before production | Approval action wired to the SNS topic |
| ECS/CodeDeploy blue-green zero-downtime deployment | two target groups, test listener, AppSpec, task definition and deployment group |
| Secrets Manager and no hard-coded credentials | RDS managed secret and ECS secret injection; secret-scanning check |
| Post-deploy health and alarm verification | `buildspecs/post-deploy.yml`, `scripts/verify-deployment.sh`, and `scripts/verify-alarms.sh` |
| CloudWatch audit logs | CodeBuild/ECS log groups, EventBridge pipeline audit group, CloudTrail, and exact-execution capture |

## Evidence states

- **Local evidence** is generated without creating AWS resources.
- **Live evidence** is deliberately absent until the owner runs the deployment;
  the zero-cost constraint prohibits claiming that a live stack exists.
- Scripts fail loudly when required live evidence is unavailable, so placeholders
  cannot be mistaken for proof.

# Test Strategy and TDD Evidence

## Constructive alignment

| Story / control | Unit | Integration | BDD |
|---|---|---|---|
| US-01 contact profile | normalisation and invalid values | persistence and audit through route | soldier updates contact details |
| US-02 leave | dates, reason, state, officer decision, ownership | persistence, audit, role denial, approval | submit, approve, invalid range |
| US-03 orders | repository scoping via route policy | signed-in user sees only own order | soldier views assignment order |
| AWS adapters | — | Moto Secrets Manager, SNS and Cognito | — |
| Infrastructure/pipeline | — | 24 CloudFormation/evidence/container contract tests + `cfn-lint` | — |

The current suite collects 68 tests: 24 unit, 14 application/AWS integration,
24 infrastructure/evidence/container contracts, and six Gherkin scenarios
across two feature files. Pytest classifications can overlap where a BDD
scenario exercises an application route. The suite exceeds the minima of five
unit, five integration, three BDD, and 15 total tests.

## TDD history

The Git history is the authoritative chronology:

The first three pairs establish the application, infrastructure/pipeline, and
safe production identity/database behavior:

1. `test(RED): define portal behavior before implementation` precedes
   `feat(GREEN): implement tested personnel portal`.
2. `test(RED): define infrastructure and pipeline contracts` precedes
   `infra(GREEN): implement validated secure AWS delivery platform`.
3. `test(RED): require safe production secret and role handling` precedes
   `security(GREEN): derive production identity and database config safely`.

A deployment-readiness audit then added twenty more RED/GREEN pairs before
changing production behavior. They cover oversized-template packaging; ALB and
Cognito token trust; observable database health; idempotent immutable image
publication; CSRF and complete logout; private-tier NAT and blue-green test
listener NACL paths; the single production approval path; zero-resource
preflight; retained-bucket cleanup; TLS-only evidence storage; scoped delivery
IAM; separate bucket empty/delete phases; and authoritative approval,
blue-green, target-health, alarm, and seven-stage evidence capture; correlated
stack/dashboard/pipeline audit proof; post-repair `IN_SYNC` drift proof; and a
real production-container build, non-root runtime and health smoke test; and
AWS-side validation of the oversized main template's complete resource graph.

The repository therefore contains twenty-three explicit RED-to-GREEN pairs. Use
`git log --oneline --grep='(RED)'` and the corresponding `'(GREEN)'` query to
inspect the chronology.

Raw outputs are retained under `reports/tdd/`. No production code was committed
between a RED contract and its corresponding GREEN implementation.

## Coverage

`pyproject.toml` enables branch coverage over `portal`, omits templates/static
from Python parsing, writes terminal/XML/HTML reports, and fails below 80%:

```bash
uv run pytest
```

Verified result: **84.15%**. The submission report is
`reports/coverage-html/index.html`. Pipeline `Build` enforces the same floor;
coverage cannot silently regress.

## AWS isolation

All integration test credentials are synthetic. `moto.mock_aws` intercepts
Secrets Manager, SNS, and Cognito calls. No test reads the configured real AWS
profile. The pipeline integration environment explicitly uses fake values.

## Pre-commit

`.pre-commit-config.yaml` runs Black, Flake8, and the full pytest coverage gate.

```bash
uv run pre-commit install
uv run pre-commit run --all-files
```

The CI pipeline repeats controls because client-side hooks can be bypassed.

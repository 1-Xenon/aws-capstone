# Test Strategy and TDD Evidence

## Constructive alignment

| Story / control | Unit | Integration | BDD |
|---|---|---|---|
| US-01 contact profile | normalisation and invalid values | persistence and audit through route | soldier updates contact details |
| US-02 leave | dates, reason, state, officer decision, ownership | persistence, audit, role denial, approval | submit, approve, invalid range |
| US-03 orders | repository scoping via route policy | signed-in user sees only own order | soldier views assignment order |
| AWS adapters | — | Moto isolation plus Floci HTTP contracts for Secrets Manager, SNS and Cognito | — |
| Infrastructure/pipeline | — | 24 CloudFormation/evidence/container contract tests + `cfn-lint` | — |

The current suite collects 73 tests using directory-based categories: 26 unit,
17 application/AWS integration, 24 infrastructure/evidence/container contracts,
and six Gherkin scenarios across two feature files. The suite exceeds the minima
of five unit, five integration, three BDD, and 15 total tests.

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

Verified result: **84.49%**. The submission report is
`reports/coverage-html/index.html`. Pipeline `Build` enforces the same floor;
coverage cannot silently regress.

## AWS isolation and emulation

All integration test credentials are synthetic. The five rubric-required tests
retain `moto.mock_aws`, while three additional contracts use explicit clients
against Floci for Secrets Manager, SNS, and Cognito. No test reads the configured
real AWS profile. Without `FLOCI_ENDPOINT_URL`, only the Floci contracts skip;
the normal isolated suite continues to run. The repository Quality Gate and the
CodeBuild integration stage start pinned Floci 1.5.33 and execute every contract.

For a local full run, Docker must be running:

```bash
uv run python scripts/test_floci.py
```

The helper owns a uniquely named Compose project, uses in-memory state, runs the
complete pytest command, and tears down only the emulator it started. Floci's
CloudFormation validation is not used as deployment proof; `cfn-lint`, template
contracts, and the read-only real-AWS validation remain authoritative.

The helper requires a running Docker Engine, Compose v2, and image-pull access.
It prints its per-process Compose project name, binds Floci only to loopback, and
accepts `FLOCI_PORT` when host port 4566 is occupied. `FLOCI_ENDPOINT_URL`
selects an already-running emulator for contracts; `AWS_ENDPOINT_URL` is the
separate application-client setting and is removed from the helper's pytest
environment so the required Moto cases remain isolated.

## Pre-commit

`.pre-commit-config.yaml` runs Black, Flake8, and the full pytest coverage gate.

```bash
uv run pre-commit install
uv run pre-commit run --all-files
```

The CI pipeline repeats controls because client-side hooks can be bypassed.

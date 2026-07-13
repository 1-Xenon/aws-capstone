# Test Strategy and TDD Evidence

## Constructive alignment

| Story / control | Unit | Integration | BDD |
|---|---|---|---|
| US-01 contact profile | normalisation and invalid values | persistence and audit through route | soldier updates contact details |
| US-02 leave | dates, reason, state, officer decision, ownership | persistence, audit, role denial, approval | submit, approve, invalid range |
| US-03 orders | repository scoping via route policy | signed-in user sees only own order | soldier views assignment order |
| AWS adapters | — | Moto Secrets Manager, SNS and Cognito | — |
| Infrastructure/pipeline | — | 10 CloudFormation contract tests + `cfn-lint` | — |

The current suite collects 40 tests and six Gherkin scenarios across two feature
files. It exceeds the minima of five unit, five integration, three BDD, and 15
total tests.

## TDD history

The Git history is the authoritative chronology:

1. `test(RED): define portal behavior before implementation` records a failing
   import before any `portal/` package exists.
2. `feat(GREEN): implement tested personnel portal` makes those 26 tests pass.
3. `test(RED): define infrastructure and pipeline contracts` records missing
   CloudFormation and buildspec failures.
4. `infra(GREEN): implement validated secure AWS delivery platform` makes all
   ten contracts and `cfn-lint` pass.
5. `test(RED): require safe production secret and role handling` records the
   missing production configuration behavior.
6. `security(GREEN): derive production identity and database config safely`
   satisfies it.

Raw outputs are retained under `reports/tdd/`. No production code was committed
between a RED contract and its corresponding GREEN implementation.

## Coverage

`pyproject.toml` enables branch coverage over `portal`, omits templates/static
from Python parsing, writes terminal/XML/HTML reports, and fails below 80%:

```bash
uv run pytest
```

Verified result: **86.33%**. The submission report is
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

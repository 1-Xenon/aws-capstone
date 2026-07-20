#!/usr/bin/env bash
set -euo pipefail

venv="${VIRTUAL_ENV:-.venv}"
python="$venv/bin/python"

fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
pass() { printf 'PASS: %s\n' "$*"; }

[[ -x "$python" ]] || fail "run uv sync --all-extras --frozen first"

"$venv/bin/black" --check portal tests scripts >/dev/null
"$venv/bin/flake8" portal tests scripts
pass "Black and Flake8"

"$python" -m pytest
pass "pytest and 80% coverage gate"

count="$("$python" -m pytest --collect-only -q --no-cov 2>/dev/null | tail -n 1 | awk '{print $1}')"
(( count >= 15 )) || fail "only $count tests collected"
unit="$(find tests/unit -name 'test_*.py' -print0 | xargs -0 rg -c '^def test_|^    def test_' | awk -F: '{s+=$2} END{print s+0}')"
integration="$(find tests/integration -name 'test_*.py' -print0 | xargs -0 rg -c '^def test_|^    def test_' | awk -F: '{s+=$2} END{print s+0}')"
scenarios="$(rg -c '^  Scenario:' features/*.feature | awk -F: '{s+=$2} END{print s+0}')"
(( unit >= 5 && integration >= 5 && scenarios >= 3 )) || fail "test category minimum not met"
pass "$count total tests; $unit unit; $integration application/AWS integration; $scenarios BDD scenarios"

"$venv/bin/cfn-lint" infrastructure/cloudformation/*.yaml
pass "CloudFormation lint"

"$venv/bin/bandit" --recursive portal --severity-level high \
  --confidence-level high --quiet
pass "Bandit HIGH severity gate"

pdf_description="$(file docs/stage1-design-thinking.pdf)"
rg -q '6 page\(s\)' <<<"$pdf_description" || fail "Stage 1 PDF is not six pages"
pass "Stage 1 six-page PDF"

"$python" - <<'PY'
from xml.etree import ElementTree
for path in [
    "docs/diagrams/aws-architecture.drawio",
    "docs/diagrams/aws-architecture.svg",
    "docs/diagrams/use-case.svg",
    "docs/diagrams/leave-sequence.svg",
]:
    ElementTree.parse(path)
for path in ["docs/diagrams/use-case.puml", "docs/diagrams/leave-sequence.puml"]:
    source = open(path, encoding="utf-8").read()
    assert source.startswith("@startuml") and source.rstrip().endswith("@enduml")
PY
pass "editable and exported diagram syntax"

for file in build.yml security.yml integration.yml post-deploy.yml; do
  [[ -s "buildspecs/$file" ]] || fail "missing buildspecs/$file"
done
for stage in Source Build SecurityScan IntegrationTest Approval Deploy Verify; do
  rg -q -- "- Name: $stage" infrastructure/cloudformation/portal.yaml ||
    fail "pipeline stage $stage missing"
done
pass "seven pipeline stages and four buildspecs"

history="$(git log --format='%s')"
for marker in \
  'test(RED): define portal behavior' \
  'feat(GREEN): implement tested personnel portal' \
  'test(RED): define infrastructure' \
  'infra(GREEN): implement validated' \
  'test(RED): require safe production' \
  'security(GREEN): derive production'; do
  rg -q -F "$marker" <<<"$history" || fail "TDD history marker missing: $marker"
done
pass "RED/GREEN Git evidence"

if rg -n --hidden -g '!.git/**' -g '!.venv/**' \
  "(AKIA[0-9A-Z]{16}|(?i:aws_secret_access_key['\"]?\s*[:=]\s*['\"]?[A-Za-z0-9/+=]{40}['\"]?)|cfut_[A-Za-z0-9_-]{20,}|-----BEGIN (RSA |EC )?PRIVATE KEY-----)" .; then
  fail "possible committed credential"
fi
pass "credential-pattern scan"

git diff --check
pass "Git whitespace check"

printf '\nAll locally provable deliverables are verified. Live AWS evidence remains opt-in.\n'

#!/usr/bin/env bash
set -euo pipefail

prefix="${1:?usage: verify-alarms.sh ALARM_PREFIX}"
mkdir -p evidence/live/post-deploy

aws cloudwatch describe-alarms \
  --alarm-name-prefix "$prefix" \
  --output json > evidence/live/post-deploy/alarms.json

count="$(aws cloudwatch describe-alarms \
  --alarm-name-prefix "$prefix" \
  --query 'length(MetricAlarms)' \
  --output text)"

if (( count < 3 )); then
  printf 'Expected at least 3 alarms; found %s\n' "$count" >&2
  exit 1
fi

bad="$(aws cloudwatch describe-alarms \
  --alarm-name-prefix "$prefix" \
  --state-value ALARM \
  --query 'length(MetricAlarms)' \
  --output text)"

if (( bad > 0 )); then
  printf '%s alarm(s) are currently in ALARM state\n' "$bad" >&2
  exit 1
fi

insufficient="$(aws cloudwatch describe-alarms \
  --alarm-name-prefix "$prefix" \
  --state-value INSUFFICIENT_DATA \
  --query 'length(MetricAlarms)' \
  --output text)"

if (( insufficient > 0 )); then
  printf '%s alarm(s) have insufficient data\n' "$insufficient" >&2
  exit 1
fi

printf 'Verified %s alarms; all have data and none are in ALARM state\n' "$count"

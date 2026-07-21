# Operations, Recovery, and Drift

## Service-level indicators

| Signal | Source | Initial objective |
|---|---|---|
| Availability | ALB healthy target count and `/health` | Two healthy tasks across two AZs |
| Latency | `ArmyPersonnelPortal/Latency` | p95 below 1,000 ms |
| Errors | `ArmyPersonnelPortal/ErrorCount` | Fewer than five 5xx responses per five minutes |
| Saturation | ECS CPU/memory | CPU below 75%; task target 60% |
| Delivery | Pipeline state events | Every release passes all seven stages |

These are demonstration thresholds, not an accredited production SLO.

## Local Floci operations

`http://127.0.0.1:8082/dashboard` combines Floci alarm, metric, log, pipeline,
notification, and CloudTrail configuration state. The pipeline Verify stage
drives a shadow ECS service from one to two real Docker tasks and back, captures
alarm/recovery SNS messages, writes and filters a log event, queries custom
metrics, sends explicit EventBridge audit events, and stores labelled JSON
evidence in S3.

Floci does not evaluate alarms automatically from metric input and does not
record live CloudTrail events. The substitute sets alarm state deterministically
and records both native event/file counts as zero. It must not be cited as AWS
CloudTrail evidence. See [FLOCI_LOCAL.md](FLOCI_LOCAL.md) for commands and the
complete boundary.

### Local stress and alarm demonstration

The stress helper sends real concurrent requests through the authentication
gateway, portal, and PostgreSQL health path. It reports throughput, response
codes, and p50/p95/p99 latency, publishes the corresponding local metric, then
explicitly moves the chosen alarms to `ALARM`. The explicit state bridge is
required because Floci 1.5.33 stores metrics but does not evaluate alarms.

```bash
python scripts/stress_floci.py run --alarm all --requests 1000 --concurrency 64
```

Inspect `http://127.0.0.1:8082/dashboard` while the alarms remain active. Reset
the metrics and alarms afterward:

```bash
python scripts/stress_floci.py recover --alarm all
```

Both commands reject non-loopback AWS and HTTP targets. CPU, latency, and error
metric values are deliberately pushed beyond the configured demonstration
thresholds; this proves notification and response wiring, not production AWS
alarm evaluation or an accredited capacity limit.

## Dashboard and alarm response

### CPU alarm

1. Check task count, ECS capacity-provider events, per-task CPU, and request
   rate.
2. Confirm the service scaled and ASG capacity registered in both AZs.
3. Inspect expensive requests and database waits.
4. Do not increase thresholds to silence a sustained condition.

### Error alarm

1. Query the dashboard’s recent 5xx log widget by request path and deployment.
2. Compare onset with CodePipeline/CodeDeploy events.
3. Stop or roll back the deployment if correlated.
4. Check database health, secret access, and application exception logs.

### Latency alarm

1. Split ALB target response time from application EMF latency.
2. Check RDS connections, CPU, storage and locks.
3. Verify task saturation and cross-AZ health.
4. Scale only after identifying whether the bottleneck is compute or database.

### Unhealthy target alarm

1. Inspect ECS stopped-task reason and `/health` database round trip.
2. Verify task security-group egress to RDS and DB ingress from task SG.
3. Confirm the image architecture and start command.
4. CodeDeploy should stop/rollback; do not force traffic to an unhealthy green
   target.

## Release response

Every release has an immutable image tag equal to the commit SHA. When Verify
fails, leave production approval closed or allow CodeDeploy rollback. To redeploy,
fix through a new test-first commit and protected-main merge; never retag an
existing image.

## Backup and recovery exercise

1. Record the automated snapshot identifier and source DB configuration.
2. Restore to a new isolated DB identifier/subnet group; never overwrite the
   running DB.
3. use a temporary task with a separate secret to validate table counts and a
   synthetic record.
4. Record restore start/end and validation results.
5. Delete the exercise database and snapshot after evidence unless retention is
   required.

The CloudFormation deletion policy creates a final snapshot, but the teardown
script deletes demonstration snapshots to honour the zero-residual-cost goal.

## Drift procedure

Run only during the evidence window:

```bash
scripts/drift-test.sh
```

The script introduces one controlled, non-listening port-9 security-group rule,
runs stack drift detection, requires `DRIFTED`, proves `AlbSecurityGroup` is
`MODIFIED`, stores JSON and table evidence, and removes the rule under a trap.
It then runs drift detection again and requires a retained `IN_SYNC`
post-repair result. After any unexpected drift:

1. capture `describe-stack-resource-drifts` output;
2. identify the CloudTrail actor and change ticket;
3. repair through CloudFormation, or explicitly remove the unauthorised change;
4. rerun detection and retain the clean result;
5. review IAM access and prevent recurrence.

## Audit queries

Useful CloudWatch Logs Insights queries:

```text
fields @timestamp, Path, StatusCode, Latency
| filter StatusCode >= 500
| sort @timestamp desc
| limit 50
```

```text
fields @timestamp, @message
| filter @message like /CodePipeline/
| sort @timestamp desc
```

CloudTrail log-file validation and S3 versioning protect evidence integrity. The
manual approval event should be correlated with approver identity and release
SHA.

## Access review

After the demonstration:

- revoke temporary API keys and Cloudflare/Safety tokens;
- inspect IAM credential last-used data;
- confirm root has no access keys and has MFA;
- remove unused Cognito synthetic users;
- confirm no public RDS snapshot, bucket, task IP, or permissive security-group
  rule remains.

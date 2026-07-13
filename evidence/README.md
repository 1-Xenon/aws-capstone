# Evidence directory

`evidence/live/` is intentionally ignored until a real stack is deployed. It
must never contain invented screenshots or placeholder claims.

During the paid evidence window, run:

```bash
CONFIRM_COSTS=YES scripts/deploy.sh
scripts/capture-evidence.sh
CONFIRM_DESTROY=YES scripts/teardown.sh
```

The capture command writes authoritative AWS CLI JSON, human-readable tables,
and deterministic PNG screenshots for:

- CloudFormation resources;
- a controlled drift detection and repair test;
- all seven CodePipeline stage states;
- the successful CodeDeploy ECS blue-green execution;
- the confirmed SNS approval subscription and audited `PutApprovalResult` event;
- stable ECS service and database-backed active target health;
- the CPU, error, latency, and unhealthy-target alarms, with no missing data.

The SNS confirmation and production approval remain human actions by design.
The capture command verifies and records their authoritative AWS states; retain
the original approval email alongside that generated CLI evidence.

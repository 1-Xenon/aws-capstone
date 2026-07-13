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

- a successfully completed CloudFormation stack and its resources;
- a controlled `DRIFTED` result followed by a repaired `IN_SYNC` result;
- the live CloudWatch dashboard;
- all seven CodePipeline actions bound to one successful execution;
- all seven action state changes recorded in the CloudWatch pipeline audit log;
- the successful CodeDeploy ECS blue-green execution ID from that pipeline run;
- the exact confirmed SNS email recipient and exact, time-bounded,
  `Approval/TeamLeadApproval=Approved` CloudTrail event;
- stable ECS service and database-backed active target health;
- the CPU, error, latency, and unhealthy-target alarms, with no missing data.

The SNS confirmation and production approval remain human actions by design.
The capture command verifies and records their authoritative AWS states; retain
the original approval email alongside that generated CLI evidence.

See `docs/COMPLETION_AUDIT.md` for the distinction between locally proven
implementation and these still-required live results.

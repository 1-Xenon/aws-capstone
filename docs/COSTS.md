# Cost Controls

The architecture is intentionally deployable but not currently deployed. A new
AWS account or Free plan does not make this required production topology free.

## Main cost drivers

- two NAT gateways plus data processing;
- Application Load Balancer hours and capacity units;
- two EC2 instances and EBS volumes (partially offset by Spot);
- Multi-AZ RDS instance/storage/backup and Performance Insights;
- CodeBuild minutes during pipeline execution;
- CloudWatch logs, metrics, alarms and dashboard;
- CloudTrail/S3 storage and inter-AZ/data-transfer usage;
- Secrets Manager secret-month and API usage.

Prices change and vary by region. Use the AWS Pricing Calculator for
`ap-southeast-1` immediately before deployment; do not rely on a static estimate
in this repository.

## Implemented controls

- deployment refuses to start without `CONFIRM_COSTS=YES`;
- teardown refuses destructive action without `CONFIRM_DESTROY=YES`;
- `db.t4g.micro`, `t3.small`/`t3a.small`, gp3 and conservative storage defaults;
- one on-demand base plus a diversified 50% Spot share and capacity rebalance;
- ECS/task scaling bounded at four instances/six tasks;
- ECR retains only 20 immutable releases;
- incomplete multipart uploads abort after seven days;
- build artifact non-current versions expire after 30 days;
- logs have explicit 90/365-day retention instead of indefinite retention;
- audit logs transition to Glacier;
- evidence workflow ends with immediate comprehensive teardown.

## Why no Savings Plan

Savings Plans require a time-based spend commitment and cannot sensibly be
created for a short capstone evidence window. They become applicable only after
measured steady-state usage, finance approval, and a real service lifetime.

## Evidence-window discipline

1. Set an AWS Budget and billing alert before deployment.
2. Record start time and responsible person.
3. Deploy, confirm SNS, execute one pipeline, capture evidence.
4. Teardown the same day.
5. Inspect all listed services and Cost Explorer for residue.
6. Revoke third-party and AWS temporary credentials.

Deletion protection and retained audit data improve reliability but conflict
with short-lived cost cleanup. `scripts/teardown.sh` explicitly handles these
resources and deletes final demonstration snapshots/buckets only after evidence
has been copied to the repository submission location.


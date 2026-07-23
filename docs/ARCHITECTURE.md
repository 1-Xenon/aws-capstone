# AWS Architecture and Design Rationale

The editable source is `docs/diagrams/aws-architecture.drawio`; the reviewable
export is `docs/diagrams/aws-architecture.svg`. The production stack targets
`ap-southeast-1` and uses `personnel.xenon.build`.

The local Floci topology preserves this production model as control-plane
metadata while using Docker for transport. RDS and ECS have real local data
planes; EC2, ELBv2, TLS, security groups, and NACLs do not. Authentication,
scaling, dashboard, notification, delivery, and audit gaps have explicit local
adapters documented in [FLOCI_LOCAL.md](FLOCI_LOCAL.md). The production template
is not modified for emulator compatibility.

## Request and data flow

1. Cloudflare provides DNS only; TLS terminates at the Application Load Balancer
   using a DNS-validated ACM certificate.
2. The ALB requires Cognito authentication. The user pool has `User`,
   `Officer`, and higher-precedence `Administrator` groups and optional
   software-token MFA.
3. The ALB sends authenticated traffic to one of two CodeDeploy-managed target
   groups. ECS tasks have no public address and accept port 8080 only from the
   ALB security group.
4. Flask applies role and ownership checks, validates input, and writes the
   business record and audit event in one database transaction.
5. Encrypted Multi-AZ PostgreSQL sits in isolated subnets with no default route.
   Its security group accepts 5432 only from the task security group.
6. RDS creates and rotates its master secret; ECS injects individual secret
   fields at task start. No password appears in a template or task environment
   property.

## Administrator management plane

The Administrator role is intentionally separate from the personnel request
path. It can read architecture health across Cognito groups, CodePipeline,
ECS/Auto Scaling, RDS, CloudWatch, and CloudTrail. Three resource-scoped,
audited controls can start the delivery pipeline, force a new ECS deployment,
or request an RDS snapshot. Application guards deny Administrator access to the
User and Officer data routes by default.

## Network layout

| Tier | AZ A | AZ B | Route |
|---|---|---|---|
| Public | `10.42.0.0/24` | `10.42.1.0/24` | Internet gateway; ALB and one NAT per AZ |
| Application | `10.42.10.0/24` | `10.42.11.0/24` | Same-AZ NAT for controlled outbound access |
| Database | `10.42.20.0/24` | `10.42.21.0/24` | No internet default route |

Each tier has an explicit network ACL. Security groups provide the stateful,
identity-based control; NACLs provide a second stateless boundary. Instances
require IMDSv2 and encrypted gp3 root volumes. The application ACL admits VPC
traffic plus only ephemeral TCP return traffic from the NAT path; application
egress remains security-group-limited to HTTPS and PostgreSQL.

## Compute and deployment

ECS uses EC2 capacity because the rubric explicitly requires an Auto Scaling
group. Two instances are spread across availability zones. A managed ECS
capacity provider scales the group from two to four; service auto scaling keeps
two to six tasks at a 60% CPU target.

The Auto Scaling group keeps one on-demand base instance and uses a diversified
50% Spot share above the base with capacity rebalancing and the
price-capacity-optimised strategy. This demonstrates appropriate Spot use while
preserving one stable production node. ECS managed termination protection
reduces task interruption risk.

CodeDeploy creates a replacement task set in the green target group, exposes it
on the authenticated 8443 test listener (permitted consistently by both the ALB
security group and public NACL), shifts traffic linearly, watches the alarms,
and retains blue for five minutes before termination. Failure, alarm, or operator
stop automatically rolls back.

## Data and recovery

- PostgreSQL 16.14, encrypted storage, Multi-AZ synchronous standby;
- seven-day automated backups, copy-tags-to-snapshot, deletion protection;
- managed password in Secrets Manager and forced TLS (`rds.force_ssl=1`);
- connection/disconnection and PostgreSQL/upgrade logs exported to CloudWatch;
- schema bootstrap is idempotent; the capstone task enables exactly two
  synthetic profiles and one synthetic order through `SEED_DEMO_DATA`. Remove
  that flag and use an accredited provisioning workflow for any real system.

## Monitoring and audit

The dashboard combines ECS CPU/memory, healthy targets, application error
count, p95 latency, and recent error logs. Deployment alarms cover:

- ECS CPU over 75%;
- at least five application errors in five minutes;
- p95 latency above one second;
- any unhealthy production target.

Flask emits each CloudWatch Embedded Metric Format record as a raw JSON stdout
event so the ECS `awslogs` stream can extract its metrics. CodeBuild and ECS
logs are retained 90 days. The post-deploy project proves ECS stability and
database-backed ALB target health, then rejects alarms in either `ALARM` or
`INSUFFICIENT_DATA`. EventBridge writes all CodePipeline pipeline, stage, and
action transitions to a 365-day log group. Multi-region CloudTrail validates
log files in an encrypted, versioned S3 bucket that transitions to Glacier and
retains audit records for seven years.

## AWS Well-Architected alignment

### Operational excellence

- Three CloudFormation templates and idempotent scripts; no console-created
  resources. The encrypted bootstrap bucket stages the main template above
  CloudFormation's direct API body limit and expires versions after seven days.
- Contract tests plus `cfn-lint` run before deployment.
- Controlled drift creation, detection, evidence capture, repair, and a complete
  teardown runbook.
- Dashboards, structured metrics, build reports, and automatic rollback.

### Security

- Cognito authentication, three-role authorization, optional MFA, private
  tiers, NACLs, least-privilege workload/build/deployment roles, IMDSv2, TLS,
  encryption at rest, managed secrets, immutable images, CloudTrail, and audit
  events.
- Synthetic data only. See `docs/SECURITY.md` for threats and residual risks.

### Reliability

- Two AZs throughout, Multi-AZ RDS, two NAT gateways, two task and instance
  minimums, health checks, capacity rebalance, blue-green rollback, database
  backup, deletion protection, and alarm-gated deployment.

### Performance efficiency

- Right-sized burstable ARM database and small compute for the demonstration;
  gp3 storage; horizontal task and capacity scaling; ALB health routing;
  Container Insights and p95 latency guide later tuning.

### Cost optimisation

- Mixed on-demand/Spot capacity, small instance classes, ECR image-count
  lifecycle, S3 transitions/expiration, log retention, opt-in deployment, and
  automated teardown. Savings Plans are deliberately not purchased for a
  short-lived capstone; they become appropriate only after a stable usage
  baseline and organisational commitment.

## Deliberate trade-offs

- Two NAT gateways and Multi-AZ RDS cost more than a single-AZ demo but are
  necessary to demonstrate the required production reliability.
- ECS on EC2 is operationally heavier than Fargate but directly evidences the
  required Auto Scaling group and Spot strategy.
- Cloudflare remains external because it is the authoritative DNS provider.
  Its token is zone-scoped and never enters AWS or Git.

# Security Model and Threat Controls

## Data handling boundary

This repository and its demonstrations contain synthetic data only. It is not
authorised to process real Army personnel, medical, assignment, or operational
data. A real accreditation would require the organisation’s GCC controls,
classification guide, data-protection impact assessment, logging policy,
incident process, vulnerability SLA, and authority to operate.

## Threat model

| Threat | Primary controls | Residual consideration |
|---|---|---|
| Stolen user credentials | Cognito, optional TOTP MFA, HTTPS, short ALB session | Enforce MFA and organisational identity federation for real use |
| User reads another profile/order | Service-number claim, route scoping, ownership tests | Add database row-level security for higher assurance |
| User spoofs Officer role | ALB identity token and Cognito access token signatures/issuers verified; role derives only from the access token's group claim; ECS reachable only from ALB | Rotate sessions and add organisational identity assurance for real use |
| Administrator inherits personnel access | Dedicated route guard; Administrator is denied from User/Officer data routes; architecture service never queries personnel tables or Cognito users | Add database row-level security and separate workforce/admin identity realms for accredited use |
| Administrator performs an unsafe control action | CSRF, exact Cognito group, enumerated operations, resource-scoped IAM, architecture audit event, CloudTrail | Require MFA, just-in-time access, and multi-person approval in GCC |
| Cross-site request submits a mutation | Global CSRF validation and per-form session token on every POST; secure, HTTP-only, SameSite session cookie | Preserve origin controls if a separate frontend is introduced |
| SQL injection | SQLAlchemy parameters, strict validators | Continue SAST and dependency scanning |
| Secret disclosure | RDS-managed password, Secrets Manager injection, NoEcho parameter, `.gitignore`, least-privilege secret access | Rotate Safety key and app signing secret after evidence window |
| Artifact or audit data intercepted | S3 bucket/object operations deny non-TLS transport; encryption, versioning, and public-access blocks are mandatory | Use customer-managed KMS keys for an accredited environment |
| Internet access to app/database | Public ALB only; no public IP for tasks/DB; isolated DB routes; SG + NACL | Restrict public ALB CIDR or add WAF for an organisational deployment |
| Malicious dependency/code | Protected branch, required CI, Bandit HIGH gate, Safety, immutable ECR tags and scan-on-push | Pin remediation SLAs and add SBOM/signing in production |
| Destructive operator action | Manual production approval, RDS/ALB deletion protection, backups, CloudTrail | Use separate deployment roles and multi-person approval in GCC |
| Undetected failure or drift | Four alarms, dashboard, EventBridge audit logs, controlled drift workflow | Integrate pager/on-call process for real operations |

## IAM approach

CloudFormation defines separate trust boundaries:

- EC2 container-instance role: ECS registration/polling, image pull, log write;
- task execution role: pull the one repository, write the one log group, read the
  database and application secrets;
- task role: application metric namespace plus enumerated Administrator
  control-plane reads and resource-scoped pipeline/ECS/RDS operations;
- CodeBuild role: artifact access, ECR publishing, task description, alarm read,
  and scoped test/coverage report publication;
- CodeDeploy role: ECS task-set and target-group traffic shifting, deployment
  artifact read, plus PassRole only for the two task roles;
- CodePipeline role: use one connection, invoke four projects, publish one SNS
  topic, deploy one application;
- EventBridge role: write pipeline state events to one log group.

No IAM statement grants `Action: "*"`; this invariant is enforced by template
contract tests. Some AWS control-plane actions require `Resource: "*"` because
the service does not support resource-level scoping; actions remain enumerated.

The default Floci developer stack leaves IAM enforcement off because its
`testing` root stand-in and unknown keys deliberately bypass evaluation. The
separate `compose.floci.iam.yaml` overlay enables enforcement in an isolated
emulator. `scripts/test_floci_iam.py` assumes a known restricted service role,
proves permitted S3 artifact work, and proves implicit cross-service and
explicit denies. This is useful local policy feedback, not a replacement for
real-AWS trust, `iam:PassRole`, resource-policy, SCP, permission-boundary, and
CloudTrail validation.

## ALB claim verification

The task receives the exact ALB ARN, Cognito pool, and app-client IDs from
CloudFormation. For every production identity token, the application requires
ES256, compares the token's `signer` and `client` headers, fetches the named
public key only from the regional AWS ALB HTTPS endpoint, verifies its signature
and expiry, and matches the signed subject to `x-amzn-oidc-identity`.

ALB user-info claims do not authoritatively carry Cognito group membership, so
authorization separately verifies the forwarded Cognito access token with the
pool's regional JWKS. It requires RS256, the exact issuer/client, `token_use` of
`access`, expiry, and the same subject before reading `cognito:groups`. Both key
sets are bounded and cached; malformed, expired, wrongly signed, or wrongly
issued tokens return HTTP 401. The role resolver prioritises Administrator over
Officer over User and returns HTTP 403 when no recognised group is present.
The ALB security group permits HTTPS egress to Cognito's public token/user-info
endpoints, while backend ingress remains restricted to the ALB security group.

Locally, `portal/local_auth_gateway.py` authenticates the deterministic users
through Floci Cognito, verifies its RS256 token, keeps it in an opaque server
session, and issues an ES256 ALB-equivalent header. The application performs its
normal independent identity/access-token checks using explicitly configured
local key URLs. Production URLs and algorithms remain the defaults, demo auth
stays disabled, and negative signature/issuer/client/subject tests guard the
local exception.

Floci, its UI, and the local CodeBuild Docker proxy can control the developer's
Docker daemon. The proxy has no host-published port and is reachable only on the
private Compose network, but it deliberately grants local build containers the
same daemon authority needed to tag and push the prebuilt image. Run this stack
only on a trusted development host; none of this wiring exists in production.

## Security scanning

The security CodeBuild stage runs:

```bash
bandit --recursive portal --severity-level high --confidence-level high
safety check --file reports/security/requirements-resolved.txt --full-report
```

Bandit’s process exit status fails the stage on HIGH findings. Safety receives
its API key through a Secrets Manager-backed CodeBuild variable. ECR scanning is
enabled on every push. Reports are pipeline artifacts and logs are retained.

## Secret rules

- Never paste tokens in chat, commits, shell arguments copied into evidence, or
  screenshots.
- Use the `capstone-deployer` non-root profile; root access keys must not exist.
- Cloudflare token permission is `Zone / DNS / Edit` for `xenon.build` only.
- Local tokens remain environment variables and are unset after use.
- Rotate or revoke Cloudflare, Safety, and temporary IAM credentials after the
  submission.

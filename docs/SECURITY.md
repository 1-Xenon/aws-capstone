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
| User spoofs Officer role | Role derived from Cognito group claim; caller role header ignored; ECS reachable only from ALB | Validate ALB JWT signature inside the app for defence in depth before real use |
| SQL injection | SQLAlchemy parameters, strict validators | Continue SAST and dependency scanning |
| Secret disclosure | RDS-managed password, Secrets Manager injection, NoEcho parameter, `.gitignore`, least-privilege secret access | Rotate Safety key and app signing secret after evidence window |
| Internet access to app/database | Public ALB only; no public IP for tasks/DB; isolated DB routes; SG + NACL | Restrict public ALB CIDR or add WAF for an organisational deployment |
| Malicious dependency/code | Protected branch, required CI, Bandit HIGH gate, Safety, immutable ECR tags and scan-on-push | Pin remediation SLAs and add SBOM/signing in production |
| Destructive operator action | Manual production approval, RDS/ALB deletion protection, backups, CloudTrail | Use separate deployment roles and multi-person approval in GCC |
| Undetected failure or drift | Four alarms, dashboard, EventBridge audit logs, controlled drift workflow | Integrate pager/on-call process for real operations |

## IAM approach

CloudFormation defines separate trust boundaries:

- EC2 container-instance role: ECS registration/polling, image pull, log write;
- task execution role: pull the one repository, write the one log group, read the
  database and application secrets;
- task role: application metric namespace only;
- CodeBuild role: artifact access, ECR publishing, task description, alarm read;
- CodeDeploy role: ECS task-set and target-group traffic shifting plus PassRole
  only for the two task roles;
- CodePipeline role: use one connection, invoke four projects, publish one SNS
  topic, deploy one application;
- EventBridge role: write pipeline state events to one log group.

No IAM statement grants `Action: "*"`; this invariant is enforced by template
contract tests. Some AWS control-plane actions require `Resource: "*"` because
the service does not support resource-level scoping; actions remain enumerated.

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

# Submission and Completion Checklist

This file distinguishes verified local deliverables from live evidence that can
exist only after the owner authorises AWS spend.

## Stage 1 — verified locally

- [x] Empathy map for active-duty User and Officer
- [x] Two Army-specific personas with goals, pain points, scenario and signal
- [x] Two user/need/insight POV statements
- [x] Five derived HMW questions
- [x] Three correctly formatted user stories with acceptance criteria
- [x] Syntactically validated PlantUML use-case diagram
- [x] Syntactically validated leave sequence diagram
- [x] Polished PDF is exactly six pages
- [ ] Replace cover metadata placeholders before submission

## Stage 2 — implementation verified locally

- [x] Editable diagrams.net AWS architecture plus SVG export
- [x] CloudFormation for certificate, VPC, six subnets, routes, three NACLs,
      security groups, ALB, ECS, EC2 ASG/capacity provider, RDS and Cognito
- [x] Workload, build, pipeline, deployment and audit IAM roles in CloudFormation
- [x] Private application and isolated database tiers
- [x] Multi-AZ encrypted RDS, minimum-two ASG/tasks and horizontal scaling
- [x] CPU, error, latency and unhealthy-target alarms plus dashboard
- [x] Mixed on-demand/Spot and S3/ECR lifecycle policies
- [x] `cfn-lint` clean and 24 infrastructure/evidence/container contracts pass
- [x] AWS `ValidateTemplate` accepts an equivalent size-bounded copy of the
      complete main-template resource graph without creating resources
- [ ] Deploy stack successfully during paid evidence window
- [ ] Run controlled drift test and retain generated PNG/JSON evidence

## Stage 3 — verified locally

- [x] 73 collected tests, exceeding all numeric minima
- [x] 26 unit and 17 application/AWS integration tests
- [x] Six BDD scenarios in two feature files traced to Stage 1
- [x] Five required AWS adapter tests isolated with Moto; three additional
      contracts exercise pinned Floci over HTTP
- [x] 84.49% branch-aware coverage with enforced 80% gate
- [x] HTML coverage report committed under `reports/coverage-html`
- [x] Black, Flake8 and pytest pre-commit hooks
- [x] RED-before-GREEN Git history and raw reports retained

## Stage 4 — implementation verified locally

- [x] GitHub source and automatic CodeConnections main trigger
- [x] Seven ordered pipeline stages
- [x] Install, Black, Flake8, pytest and 80% coverage gate
- [x] Bandit HIGH/HIGH failure gate and Safety dependency scan
- [x] Moto, Floci AWS contract and BDD integration stage
- [x] SNS manual approval before deploy with no bypass stage
- [x] CodeDeploy ECS blue-green with two target groups/test listener/rollback
- [x] Post-deploy database health and alarm verification
- [x] Exact-execution evidence validator for stack status, dashboard, pipeline
      actions, audit logs, approval recipient/event and CodeDeploy execution
- [x] Protected Quality Gate builds and starts the production image, proves the
      process is non-root and validates database-backed `/health`
- [x] Secrets Manager injection and no hard-coded credentials
- [x] CodeBuild, pipeline state, CloudTrail and S3 audit logging
- [x] GitHub `main` protection confirmed with strict `Quality Gate`, enforced
      for administrators; force-pushes and deletions disabled
- [x] Read-only deployment preflight fails before provisioning when an account
      or workstation prerequisite is unavailable
- [ ] Enable CodeDeploy for account `952409747341` in `ap-southeast-1`
      (the current preflight returns `SubscriptionRequiredException`)
- [ ] Install and start Docker on the host used for the live deployment
- [ ] Authorize generated GitHub AWS connection
- [ ] Confirm SNS subscription
- [ ] Execute and manually approve one production pipeline
- [ ] Capture successful seven-stage and blue-green evidence
- [ ] Capture controlled `DRIFTED` and repaired `IN_SYNC` results

## Final quality gate

```bash
scripts/verify-deliverables.sh
```

The verifier must pass before push/submission. Live-evidence items remain honest
unchecked requirements until the zero-dollar constraint is temporarily lifted;
automation must never replace them with fabricated proof.

# Floci implementation goal

Status: Complete; pushed to `origin/feature/floci-integration`

Created: 20 July 2026

Floci baseline: `floci/floci:1.5.33-compat`

## Objective

Close the project's Floci service and integration gaps so the local environment
can exercise the application, authentication, database, delivery pipeline,
scaling, notifications, monitoring, and audit paths end to end where Floci
supports them.

Use explicit local substitutes for AWS APIs or integrations that Floci does not
implement. Preserve the production CloudFormation architecture and security
semantics, keep the complete test suite passing, identify synthetic resources
automatically, and document every irreducible emulator boundary.

The goal is not satisfied merely because a resource appears in the Floci UI or
a stack reaches `CREATE_COMPLETE`: each required behavior must execute, be
covered by a test, or be labelled as a substitute/boundary.

## Delivered outcomes

| Area | Verified outcome |
| --- | --- |
| Application data plane | Real Floci RDS PostgreSQL and real Docker-backed ECS portal; `/health` performs a database query |
| Authentication | Real Floci Cognito password authentication and keys for User, Officer, and Administrator; local gateway supplies and the portal verifies the ALB-facing identity contract |
| User workflows | User and Officer identities reach their authorized routes; Administrator reaches only architecture control; route/integration/BDD tests cover profile, leave, approval, cancellation, orders, and role boundaries |
| Administrator control | Floci-backed identity, pipeline, ECS/Auto Scaling, RDS, alarm, and CloudTrail state plus an audited S3 recovery-checkpoint substitute; production uses the real RDS snapshot API |
| Delivery | Packaged S3 source drives seven CodePipeline stages, six real CodeBuild projects, local ECR publication, SNS notification, manual approval, CodeDeploy, real ECS image replacement, and verification |
| Scaling | A deterministic substitute changes a real shadow ECS service from one to two tasks and back to one |
| Notifications | Approval, alarm, recovery, and audit messages are delivered through confirmed SNS HTTP subscriptions to an inspectable collector |
| Monitoring | Metrics, logs, alarm state, ECS health, pipeline state, and notification counts are queryable through the local operations dashboard |
| Audit | EventBridge/SNS/HTTP and labelled S3 evidence capture the local release; evidence explicitly records that native CloudTrail events/files are absent |
| IAM | A separate enforcement profile assumes a restricted role, permits declared S3 operations, and denies unrelated/explicitly denied actions |
| CloudFormation fidelity | Runtime inventory detects 42 placeholders among 108 stack resources and records an explicit handling decision for every one |
| Production isolation | The production template is unchanged; local behavior is selected only by Compose/direct bootstrap resources and local build variables |

The complete service-by-service classification is in
[Local AWS environment with Floci](FLOCI_LOCAL.md).

## Completed delivery plan

### Phase 1: Protect the baseline

- [x] Generate the Floci resource inventory and fail on an unacknowledged
  placeholder.
- [x] Distinguish control-plane presence from a working data plane with health,
  workflow, scaling, delivery, and operations contracts.
- [x] Keep the complete tests, coverage, formatting, lint, security, template,
  and Compose gates green.

### Phase 2: Run the application data plane

- [x] Create a shared Docker network for Floci-managed services.
- [x] Run RDS in real mode and initialize PostgreSQL schema and synthetic data.
- [x] Create the local ECR repository and publish immutable pipeline tags to its
  real OCI registry.
- [x] Run the portal and scaling probe as real ECS services/tasks.
- [x] Make `/health` prove a successful PostgreSQL query.
- [x] Keep EC2 and ELBv2 explicitly in mock/control-plane mode and document the
  Docker runtime boundary.

### Phase 3: Reproduce the authentication boundary

- [x] Reconcile deterministic User, Officer, and Administrator identities/groups in Cognito.
- [x] Use configurable local issuer, JWKS, and ALB public-key endpoints without
  changing production defaults.
- [x] Replace the unavailable hosted UI/ALB Cognito action with a local gateway.
- [x] Verify positive User/Officer/Administrator requests and all relevant negative token
  cases.
- [x] Keep demo session authentication disabled and separate.

### Phase 4: Execute the delivery pipeline

- [x] Package the repository as a local S3 source artifact.
- [x] Configure executable build, security, integration, notify, deploy, and
  verify CodeBuild projects with the real buildspec content.
- [x] Execute formatting, lint, tests, coverage, security, ECR publication,
  integration/BDD, notification, deployment, and post-deploy verification.
- [x] Exercise all seven pipeline stages and the manual approval gate.
- [x] Exercise CodeDeploy's ECS task-set control plane and use an explicit local
  stop/start adapter to run the promoted ECR revision; document the remaining
  traffic-shift data-plane boundary.
- [x] Preserve the production CodeStar and `CodeDeployToECS` definitions.

### Phase 5: Scaling, notifications, and observability

- [x] Implement and test the real-ECS scaling substitute.
- [x] Capture and assert the production-shaped approval notification locally.
- [x] Verify logs and custom metrics through Floci APIs.
- [x] Verify alarm configuration, alarm/recovery state, and message delivery.
- [x] Provide the local operations dashboard and pipeline audit collector.
- [x] Mark the absence of native CloudTrail recording in generated evidence.

### Phase 6: Security and fidelity

- [x] Add the isolated IAM-enforcement Compose overlay and runner.
- [x] Prove restricted assumed-role allows and denies.
- [x] Retain production HTTPS, Cognito ALB authentication, private placement,
  encryption, managed secrets, retention, least privilege, and approval
  contracts.
- [x] Guard local pipeline/drain/ECR utilities against non-local endpoints.

### Phase 7: Final verification and documentation

- [x] Run the full coverage-gated suite against the clean full stack.
- [x] Run Black, Flake8, Bandit, `cfn-lint`, and both Compose validations.
- [x] Run a bootstrap after removing all prior Compose/runtime state.
- [x] Run User/Officer authentication, application workflows, and the
  Administrator management plane.
- [x] Run a complete local delivery pipeline and inspect its notifications,
  operational evidence, and ECR image.
- [x] Update the README and application, architecture, testing, pipeline,
  operations, and security documentation.
- [x] Publish a support matrix separating implemented, substituted, mocked,
  synthetic, and unsupported behavior.

Final live proof on 20 July 2026: pipeline execution
`94ca9b59-80cd-4fcb-8d87-47f1bc3b0eda` completed all eight actions; ECR tag
`floci-4`, the primary CodeDeploy task set, and running ECS task definition
revision 6 matched; portal and authentication health checks were healthy.

## Definition of done audit

1. **Clean start:** Compose reaches healthy without console setup.
2. **Real portal/database:** the portal runs as an ECS task and its health query
   reaches the real Floci PostgreSQL container.
3. **Authentication:** Cognito-backed User, Officer, and Administrator flows use the verified
   application-facing ALB contract, including negative cases.
4. **Application workflows:** route, integration, and BDD suites pass against
   persisted application data.
5. **Delivery:** source, build, ECR, security, integration, approval,
   CodeDeploy, and verification execute in one local pipeline.
6. **Operations:** scaling, approval, metrics, logs, alarms, events, and audit
   evidence are verified or explicitly substituted.
7. **Inventory:** every synthetic CloudFormation resource is detected and
   classified automatically.
8. **Quality:** full tests and coverage, formatting, lint, security scan,
   `cfn-lint`, and Compose validation pass.
9. **Production preservation:** `portal.yaml` has no local integration changes.
10. **Boundaries:** every remaining emulator limitation and its production
    validation strategy is documented in `FLOCI_LOCAL.md`.

## References

- [Floci services](https://floci.io/floci/services/)
- [Floci CloudFormation](https://floci.io/floci/services/cloudformation/)
- [Floci Cognito](https://floci.io/floci/services/cognito/)
- [Floci ECS](https://floci.io/floci/services/ecs/)
- [Floci RDS](https://floci.io/floci/services/rds/)
- [Floci ECR](https://floci.io/floci/services/ecr/)
- [Floci IAM](https://floci.io/floci/services/iam/)
- [Floci CodeBuild](https://floci.io/floci/services/codebuild/)
- [Floci CodeDeploy](https://floci.io/floci/services/codedeploy/)
- [Floci CodePipeline](https://floci.io/floci/services/codepipeline/)
- [Floci CloudWatch](https://floci.io/floci/services/cloudwatch/)
- [Floci CloudTrail](https://floci.io/floci/services/cloudtrail/)

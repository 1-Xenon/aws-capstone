## Scenario Brief
The Army has been tasked to build and deploy a new Personnel Portal — a web application allowing active-duty personnel to manage profiles, submit leave requests, and view assignment orders. The portal will be deployed on AWS GCC (Government Commercial
Cloud) and must meet the Army's security and operational requirements. Your team is the DevOps engineering team. You must design, implement, and demonstrate a complete, secure DevOps pipeline — from design thinking artefacts through to a deployed, monitored, and auditable application.

## Stage 1: Design Thinking Artefacts (15%)
### Required Deliverables
- Completed Empathy Map (2 user types: User, Officer)
- 2 User Personas with goals, pain points, and usage scenarios
- 2 POV statements (user + need + insight format)
- 5 HMW (How Might We) questions derived from POV statements
- System Use Case diagram (UML) covering top 3 user stories
- Sequence diagram for the leave request flow (soldier → system → DB)

### Assessment Criteria
- Empathy map reflects genuine user understanding (not generic)
- POV statements are human-centred and actionable
- UML diagrams are syntactically correct and match the scenario
- User stories written as "As a [user], I want [goal], so that [benefit]"

Format of Deliverable: PDF Document or Miro Board export. Maximum 6 pages

## Stage 2: AWS Infrastructure & Infrastructure as Code (20%)
### Required Deliverables
- AWS architecture diagram (draw.io or Lucidchart)
- CloudFormation template(s): VPC, subnets, security groups, EC2/ECS, RDS/DynamoDB
- IAM roles and policies defined in CloudFormation (least privilege)
- CloudWatch dashboard with at least 3 custom alarms (CPU, error rate, latency)
- Evidence of drift detection test (screenshot of CloudFormation drift result)

### Assessment Criteria
- Operational Excellence: IaC used, no manual console changes
- Security: least-privilege IAM, private subnets for app/db, NACLs configured
- Reliability: Multi-AZ database, Auto Scaling group present
- Performance: appropriate instance types and storage class selection
- Cost: Spot/Savings Plans where applicable, lifecycle policies on S3

Format of Deliverable: CloudFormation template files in this project folder, this folder is to be a git repo

## Stage 3: TDD Test Suite (20%)
### Required Deliverables
- Minimum 15 pytest tests (mix: ≥5 unit, ≥5 integration, ≥3 BDD)
- Mocked AWS calls (moto) in integration tests — no real AWS calls in test suite
- BDD feature file (Gherkin) for at least 2 user stories from Phase 1
- Coverage report showing ≥80% on application code (pytest-cov)
- Pre-commit configuration (black + flake8 + pytest) committed to repo

### Assessment Criteria
- Tests written BEFORE production code (evidenced by Git commit history)
- Tests are meaningful — test behaviour, not implementation details
- Coverage report included and meets the 80% threshold
- BDD scenarios trace back to user stories from Phase 1 (constructive alignment)
- No production code committed without a corresponding failing test first

Format of Deliverable: Coverage HTML report in /reports folder

## Stage 4: CI/CD Pipeline (20%)
### Required Deliverables
- Source: CodeCommit or GitHub — branch protection on main branch
- Build: CodeBuild — install, lint (flake8), unit tests (pytest)
- Security scan: CodeBuild phase — Bandit SAST + Safety dependency check
- Integration tests: CodeBuild — pytest integration test suite
- Approval gate: Manual approval via CodePipeline + SNS email notification to team lead
- Deploy: Blue/green deployment to Elastic Beanstalk or ECS
- Monitoring: Post-deploy CloudWatch alarm verification step

### Assessment Criteria
- Pipeline triggered automatically on push to main branch
- Security scan stage FAILS the pipeline if Bandit finds HIGH severity issues
- Coverage threshold enforced — build fails if coverage drops below 80%
- Secrets accessed from Secrets Manager — no hardcoded credentials anywhere
- Deployment achieves zero-downtime (blue/green strategy)
- Approval gate present and sends SNS notification before production deploy
- All pipeline stages logged to CloudWatch Logs for audit trail

Format of Deliverable: Production deployment MUST require manual approval. No exceptions.

## Rubrics
### Stage 1
Distinction: All artefacts complete, Army-specific, insightful empathy, UML syntactically perfect, user stories in correct format with acceptance criteria
Pass: Most artefacts complete, some Army context, UML mostly correct, user stories present
Fail: Artefacts missing, generic content, UML incorrect or absent

### Stage 2
Distinction: CloudFormation deploys successfully, all Well-Architected pillars addressed, Multi-AZ, least-privilege IAM, CloudWatch dashboards live, drift test evidenced
Pass: CloudFormation mostly works, 3/5 pillars addressed, basic monitoring present
Fail: Manual console setup, no CloudFormation, security gaps, no monitoring

### Stage 3
Distinction: ≥15 tests, ≥80% coverage, BDD traces to user stories, TDD evidenced in Git history, all tests pass in pipeline pre-commit configured
Pass: ≥10 tests, ≥70% coverage, some BDD present, most tests pass in pipeline
Fail: Fewer than 10 tests, <60% coverage, no BDD, tests not integrated in pipeline

### Stage 4
Distinction: All 7 stages present, auto-triggers on push, security scan breaks on HIGH, blue/green deployment, zero hardcoded secrets, approval gate with SNS, all logs to CloudWatch
Pass: 4-6 stages present, pipeline mostly works, some security controls, deployment works
Fail: Fewer than 4 stages, pipeline doesn't trigger, secrets hardcoded, no security scan



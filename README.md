# Army Personnel Portal

This repository implements the four-stage AWS DevOps capstone described in
`PROJECT_SPECIFICATIONS.MD`. It is designed as an Army-specific personnel
portal where authenticated personnel maintain profiles, submit leave requests,
and view assignment orders, while officers review leave with a complete audit
trail.

## Delivery status

The project is being developed test-first. The Git history intentionally keeps
the red and green TDD commits required by the assessment. No AWS resources are
created merely by cloning or testing this repository.

The final repository contains:

- Stage 1 design-thinking artefacts and a six-page PDF;
- Stage 2 CloudFormation, architecture diagrams, monitoring, and drift tooling;
- Stage 3 unit, mocked-AWS integration, and BDD tests with HTML coverage;
- Stage 4 CodePipeline/CodeBuild/CodeDeploy blue-green delivery automation;
- deployment, teardown, evidence, security, and operations runbooks.

See [the requirements traceability matrix](docs/REQUIREMENTS_TRACEABILITY.md)
for the authoritative map from each rubric item to its implementation and
verification evidence.

> **Cost guardrail:** the infrastructure is not deployed during the local
> build. Follow `docs/DEPLOYMENT.md` only when AWS charges are acceptable, then
> run the teardown procedure immediately after evidence collection.


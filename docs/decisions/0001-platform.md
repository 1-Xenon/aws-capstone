# ADR 0001: Portal platform

- Status: Accepted
- Date: 2026-07-13

## Context

The rubric requires Python tests, private application/database tiers, an Auto
Scaling group, Multi-AZ data storage, and blue-green deployment. The deployment
must also be reproducible with CloudFormation.

## Decision

Use Python 3.12 and Flask for the application. Package it as an OCI container
and run it on Amazon ECS using EC2 capacity supplied by an Auto Scaling group.
Place an Application Load Balancer in public subnets, ECS instances and tasks in
private application subnets, and PostgreSQL RDS in isolated database subnets.
Use CodeDeploy's ECS blue-green controller and Amazon Cognito for authentication.

## Consequences

This directly satisfies the explicit Auto Scaling group and blue-green rubric
items and permits deterministic local testing. It costs more than a minimal
single-instance demonstration, so all provisioning is opt-in and paired with
automated teardown.


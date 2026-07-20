# Application Design

## Capabilities

The Flask application implements three aligned user stories:

- personnel view and update their own email and phone;
- personnel submit, track, and cancel pending leave;
- officers approve or reject pending leave with a comment;
- personnel view only their own assignment orders;
- every state-changing operation records an attributable audit event.

The interface is responsive and carries an `OFFICIAL (CLOSED)` demonstration
marking. All repository fixtures use reserved `.test` email addresses and
synthetic service numbers.

## Structure

| Component | Responsibility |
|---|---|
| `portal/domain.py` | Immutable leave domain record and state transitions |
| `portal/services/` | Input and business-policy validation |
| `portal/repositories.py` | SQLAlchemy persistence adapters and audit writes |
| `portal/routes.py` | HTTP orchestration, authorization, commits/rollbacks |
| `portal/auth.py` | Signed session in demo; ALB/Cognito claims in production |
| `portal/aws.py` | Testable AWS client/adapters for Secrets Manager, SNS and Cognito |
| `portal/local_auth_gateway.py` | Local Cognito sign-in and ALB-equivalent identity front door |
| `portal/local_operations.py` | Local SNS capture and operations dashboard substitute |
| `portal/models.py` | Profile, leave, assignment and audit schema |

Business services depend on repository interfaces, not Flask or AWS. Unit tests
therefore exercise behavior without implementation coupling. Route tests use a
real temporary SQLite database. Required isolated AWS adapter tests use Moto;
additional contracts send boto3 requests to a disposable Floci endpoint.

`create_aws_client` uses the normal boto3 credential chain for AWS. It accepts a
local endpoint only when `AWS_ENDPOINT_URL` is explicitly configured and then
uses synthetic credentials, preventing emulator defaults from leaking into the
production path. The full Floci profile also runs the portal against a real
Floci-managed PostgreSQL container and ECS task. Its authentication gateway
uses real Floci Cognito identities and keys to reproduce the application-facing
ALB header contract. It does not claim to reproduce the production HTTPS ALB,
VPC enforcement, or hosted Cognito UI; see [FLOCI_LOCAL.md](FLOCI_LOCAL.md).

## Leave state model

```text
PENDING ── Officer approve ──> APPROVED
   │
   ├────── Officer reject ───> REJECTED
   │
   └────── Owner cancel ─────> CANCELLED
```

Terminal states cannot be decided again. An owner cannot cancel another user’s
request. The application and audit event share the same database transaction.

## Authentication boundary

In production, the public listener authenticates with Cognito before forwarding.
ECS only accepts the ALB security group. The application verifies the token's
regional ES256 signature, expected ALB signer ARN, Cognito client ID, expiry,
and subject. It separately verifies the forwarded Cognito RS256 access token's
pool issuer, app client, access-token use, expiry, and matching subject before
deriving `Officer` from `cognito:groups`; it ignores caller role headers. The
Cognito `custom:service_number` user-info attribute binds portal ownership to
the personnel record.

`DEMO_AUTH_ENABLED` is false by default and explicitly false in CloudFormation.
When enabled locally, the signed Flask session offers fixed synthetic User and
Officer identities. It must never be enabled in AWS.

Every state-changing route is POST-only and protected by Flask-WTF's global
CSRF check. Each rendered profile, leave, decision, cancellation, and sign-out
form includes the session-bound token. Production session cookies are Secure,
HTTP-only, and SameSite=Lax.

Sign-out clears the Flask session, expires the base ALB authentication cookie
and all four possible shards, then redirects through Cognito's configured logout
endpoint back to the allowed portal root URL.

For the assessed AWS demonstration, `SEED_DEMO_DATA=true` creates the same two
synthetic profiles and one order idempotently so Cognito users have demonstrable
content. It does not enable demo authentication. A real system must remove this
flag and provision profiles through an accredited personnel-data integration.

## Database configuration

Production receives host/name plus individual username/password secret fields.
`database_url_from_environment` percent-encodes credentials and forces
`sslmode=require`. An explicit `DATABASE_URL` is accepted only for local and test
environments. No credentials are logged.

## Operational behavior

- `/health` performs a database round trip and is used by the container and ALB.
- Each request emits latency and server-error EMF as one raw JSON stdout event,
  suitable for metric extraction by the ECS `awslogs` stream.
- Security response headers deny framing and MIME sniffing and establish a
  same-origin Content Security Policy.
- Gunicorn runs two workers with four threads each as a conservative starting
  point; CloudWatch evidence should guide changes.

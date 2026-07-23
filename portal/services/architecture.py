from __future__ import annotations

from datetime import datetime, timezone
import json

from botocore.exceptions import BotoCoreError, ClientError

from portal.aws import create_aws_client


class ArchitectureOperationError(RuntimeError):
    """A safe, user-facing failure from an Administrator control operation."""


class ArchitectureService:
    """Scoped control plane for the Administrator role.

    The service deliberately uses AWS control-plane metadata only. It never
    queries personnel tables or returns Cognito user records.
    """

    def __init__(self, config, client_factory=create_aws_client, clock=None):
        self.config = config
        self.client_factory = client_factory
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._clients = {}

    def _client(self, service_name: str):
        if service_name not in self._clients:
            self._clients[service_name] = self.client_factory(service_name, self.config)
        return self._clients[service_name]

    def _required(self, name: str) -> str:
        value = self.config.get(name, "")
        if not value:
            raise ArchitectureOperationError(f"{name} is not configured")
        return value

    @staticmethod
    def _failure(error: Exception) -> str:
        if isinstance(error, ClientError):
            return error.response.get("Error", {}).get("Code", "AWS service error")
        return error.__class__.__name__

    def _section(self, title: str, settings: tuple[str, ...], loader) -> dict:
        missing = [name for name in settings if not self.config.get(name)]
        if missing:
            return {
                "title": title,
                "status": "UNCONFIGURED",
                "facts": [
                    {
                        "label": "Required settings",
                        "value": ", ".join(missing),
                    }
                ],
            }
        try:
            section = loader()
        except (BotoCoreError, ClientError, KeyError, IndexError) as error:
            return {
                "title": title,
                "status": "UNAVAILABLE",
                "facts": [
                    {
                        "label": "Control-plane response",
                        "value": self._failure(error),
                    }
                ],
            }
        return {"title": title, **section}

    def overview(self) -> list[dict]:
        return [
            self._section(
                "Identity",
                ("COGNITO_USER_POOL_ID",),
                self._identity,
            ),
            self._section(
                "Delivery",
                ("ADMIN_PIPELINE_NAME",),
                self._delivery,
            ),
            self._section(
                "Compute",
                (
                    "ADMIN_ECS_CLUSTER",
                    "ADMIN_ECS_SERVICE",
                    "ADMIN_AUTO_SCALING_GROUP",
                ),
                self._compute,
            ),
            self._section(
                "Data and recovery",
                ("ADMIN_DATABASE_IDENTIFIER",),
                self._data,
            ),
            self._section(
                "Observability and audit",
                ("ADMIN_ALARM_PREFIX", "ADMIN_CLOUDTRAIL_NAME"),
                self._observability,
            ),
        ]

    def _identity(self) -> dict:
        groups = self._client("cognito-idp").list_groups(
            UserPoolId=self.config["COGNITO_USER_POOL_ID"]
        )["Groups"]
        names = sorted(group["GroupName"] for group in groups)
        return {
            "status": "READY" if "Administrator" in names else "ATTENTION",
            "facts": [
                {"label": "Cognito groups", "value": ", ".join(names)},
                {
                    "label": "Administrator group",
                    "value": "Configured" if "Administrator" in names else "Missing",
                },
            ],
        }

    def _delivery(self) -> dict:
        state = self._client("codepipeline").get_pipeline_state(
            name=self.config["ADMIN_PIPELINE_NAME"]
        )
        stages = []
        statuses = []
        for stage in state.get("stageStates", []):
            actions = stage.get("actionStates", [])
            status = (
                actions[0].get("latestExecution", {}).get("status", "Not started")
                if actions
                else "Not started"
            )
            stages.append(f"{stage['stageName']}: {status}")
            statuses.append(status)
        attention = {"Failed", "Stopped", "Abandoned"}
        return {
            "status": "ATTENTION" if attention.intersection(statuses) else "READY",
            "facts": [
                {"label": "Pipeline", "value": self.config["ADMIN_PIPELINE_NAME"]},
                {
                    "label": "Stage state",
                    "value": " · ".join(stages) or "No executions yet",
                },
            ],
        }

    def _compute(self) -> dict:
        service = self._client("ecs").describe_services(
            cluster=self.config["ADMIN_ECS_CLUSTER"],
            services=[self.config["ADMIN_ECS_SERVICE"]],
        )["services"][0]
        groups = self._client("autoscaling").describe_auto_scaling_groups(
            AutoScalingGroupNames=[self.config["ADMIN_AUTO_SCALING_GROUP"]]
        )["AutoScalingGroups"]
        group = groups[0]
        desired = int(service.get("desiredCount", 0))
        running = int(service.get("runningCount", 0))
        pending = int(service.get("pendingCount", 0))
        return {
            "status": ("READY" if running >= desired and pending == 0 else "ATTENTION"),
            "facts": [
                {
                    "label": "ECS service",
                    "value": (
                        f"{running} running / {desired} desired / {pending} pending"
                    ),
                },
                {
                    "label": "EC2 capacity",
                    "value": (
                        f"{group['DesiredCapacity']} desired "
                        f"({group['MinSize']}–{group['MaxSize']})"
                    ),
                },
            ],
        }

    def _data(self) -> dict:
        database = self._client("rds").describe_db_instances(
            DBInstanceIdentifier=self.config["ADMIN_DATABASE_IDENTIFIER"]
        )["DBInstances"][0]
        status = database.get("DBInstanceStatus", "unknown")
        return {
            "status": "READY" if status == "available" else "ATTENTION",
            "facts": [
                {"label": "Database", "value": status},
                {
                    "label": "Resilience",
                    "value": (
                        f"Multi-AZ: {'yes' if database.get('MultiAZ') else 'no'} · "
                        f"backup retention: {database.get('BackupRetentionPeriod', 0)}d"
                    ),
                },
            ],
        }

    def _observability(self) -> dict:
        alarms = (
            self._client("cloudwatch")
            .describe_alarms(AlarmNamePrefix=self.config["ADMIN_ALARM_PREFIX"])
            .get("MetricAlarms", [])
        )
        alarm_counts = {}
        for alarm in alarms:
            state = alarm.get("StateValue", "UNKNOWN")
            alarm_counts[state] = alarm_counts.get(state, 0) + 1
        trail = self._client("cloudtrail").get_trail_status(
            Name=self.config["ADMIN_CLOUDTRAIL_NAME"]
        )
        is_logging = bool(trail.get("IsLogging"))
        status = (
            "ATTENTION" if alarm_counts.get("ALARM", 0) or not is_logging else "READY"
        )
        counts = ", ".join(
            f"{name}: {count}" for name, count in sorted(alarm_counts.items())
        )
        return {
            "status": status,
            "facts": [
                {"label": "CloudWatch alarms", "value": counts or "None configured"},
                {
                    "label": "CloudTrail",
                    "value": "Logging" if is_logging else "Not logging",
                },
            ],
        }

    def start_pipeline(self) -> dict:
        name = self._required("ADMIN_PIPELINE_NAME")
        try:
            response = self._client("codepipeline").start_pipeline_execution(name=name)
        except (BotoCoreError, ClientError) as error:
            raise ArchitectureOperationError(self._failure(error)) from error
        return {
            "message": f"Pipeline {name} started",
            "resource_id": response["pipelineExecutionId"],
        }

    def redeploy_service(self) -> dict:
        cluster = self._required("ADMIN_ECS_CLUSTER")
        service = self._required("ADMIN_ECS_SERVICE")
        try:
            response = self._client("ecs").update_service(
                cluster=cluster,
                service=service,
                forceNewDeployment=True,
            )
        except (BotoCoreError, ClientError) as error:
            raise ArchitectureOperationError(self._failure(error)) from error
        deployment_id = (
            response["service"].get("deployments", [{}])[0].get("id", service)
        )
        return {
            "message": f"New deployment requested for {service}",
            "resource_id": deployment_id,
        }

    def create_database_snapshot(self) -> dict:
        database = self._required("ADMIN_DATABASE_IDENTIFIER")
        timestamp = self.clock().astimezone(timezone.utc).strftime("%Y%m%d%H%M%S")
        suffix = f"-administrator-{timestamp}"
        identifier = f"{database[: 64 - len(suffix)]}{suffix}"
        if self.config.get("ADMIN_SNAPSHOT_MODE") == "floci-evidence":
            return self._create_floci_recovery_checkpoint(
                database,
                identifier,
                timestamp,
            )
        try:
            response = self._client("rds").create_db_snapshot(
                DBSnapshotIdentifier=identifier,
                DBInstanceIdentifier=database,
            )
        except (BotoCoreError, ClientError) as error:
            raise ArchitectureOperationError(self._failure(error)) from error
        return {
            "message": f"Recovery snapshot {identifier} requested",
            "resource_id": response["DBSnapshot"]["DBSnapshotIdentifier"],
        }

    def _create_floci_recovery_checkpoint(
        self,
        database: str,
        identifier: str,
        timestamp: str,
    ) -> dict:
        bucket = self._required("ADMIN_RECOVERY_BUCKET")
        key = f"local/evidence/{identifier}.json"
        payload = {
            "database": database,
            "identifier": identifier,
            "recorded_at": timestamp,
            "substitute": "Floci does not implement the RDS snapshot API",
        }
        try:
            self._client("s3").put_object(
                Bucket=bucket,
                Key=key,
                Body=json.dumps(payload, sort_keys=True).encode(),
                ContentType="application/json",
                Metadata={"floci-recovery-checkpoint": "true"},
            )
        except (BotoCoreError, ClientError) as error:
            raise ArchitectureOperationError(self._failure(error)) from error
        return {
            "message": (
                f"Local recovery checkpoint {identifier} recorded "
                "(Floci snapshot substitute)"
            ),
            "resource_id": identifier,
        }

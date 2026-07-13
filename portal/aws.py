from __future__ import annotations

import json


class SecretsStore:
    def __init__(self, client):
        self.client = client

    def get_json(self, secret_id: str) -> dict:
        value = self.client.get_secret_value(SecretId=secret_id)["SecretString"]
        parsed = json.loads(value)
        if not isinstance(parsed, dict):
            raise ValueError("Secret must contain a JSON object")
        return parsed


class SnsNotifier:
    def __init__(self, client, topic_arn: str):
        self.client = client
        self.topic_arn = topic_arn

    def deployment_approval_requested(self, release: str) -> str:
        response = self.client.publish(
            TopicArn=self.topic_arn,
            Subject="Army Personnel Portal production approval",
            Message=f"Production approval is required for release {release}.",
        )
        return response["MessageId"]


class CognitoDirectory:
    ROLES = {"User", "Officer"}

    def __init__(self, client, user_pool_id: str):
        self.client = client
        self.user_pool_id = user_pool_id

    def provision(self, email: str, role: str):
        if role not in self.ROLES:
            raise ValueError("Unknown portal role")
        self.client.admin_create_user(
            UserPoolId=self.user_pool_id,
            Username=email,
            UserAttributes=[
                {"Name": "email", "Value": email},
                {"Name": "email_verified", "Value": "true"},
            ],
            MessageAction="SUPPRESS",
        )
        self.client.admin_add_user_to_group(
            UserPoolId=self.user_pool_id, Username=email, GroupName=role
        )

from __future__ import annotations

from portal import local_operations


class FakeSns:
    def __init__(self):
        self.confirmations = []

    def confirm_subscription(self, **request):
        self.confirmations.append(request)
        return {"SubscriptionArn": "arn:local:subscription"}


def test_notification_collector_captures_and_clears_messages():
    client = local_operations.app.test_client()
    client.delete("/notifications")

    response = client.post(
        "/sns/approvals",
        json={"Type": "Notification", "Message": "Approve release 42"},
    )
    assert response.status_code == 202
    records = client.get("/notifications/approvals").get_json()["records"]
    assert records[0]["payload"]["Message"] == "Approve release 42"

    assert client.delete("/notifications").status_code == 204
    assert client.get("/notifications/approvals").get_json()["records"] == []


def test_notification_collector_confirms_sns_subscription(monkeypatch):
    fake_sns = FakeSns()
    monkeypatch.setattr(local_operations, "_aws_client", lambda service: fake_sns)
    client = local_operations.app.test_client()

    response = client.post(
        "/sns/audit",
        json={
            "Type": "SubscriptionConfirmation",
            "TopicArn": "arn:aws:sns:ap-southeast-1:000000000000:audit",
            "Token": "confirmation-token",
        },
    )

    assert response.status_code == 200
    assert fake_sns.confirmations == [
        {
            "TopicArn": "arn:aws:sns:ap-southeast-1:000000000000:audit",
            "Token": "confirmation-token",
        }
    ]


def test_notification_collector_rejects_unknown_channels():
    client = local_operations.app.test_client()
    assert client.post("/sns/unknown", json={}).status_code == 404
    assert client.get("/notifications/unknown").status_code == 404

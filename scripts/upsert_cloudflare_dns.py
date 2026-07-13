#!/usr/bin/env python3
"""Create or update one Cloudflare DNS record using a zone-scoped token."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


API = "https://api.cloudflare.com/client/v4"


def request(method: str, path: str, payload: dict | None = None) -> dict:
    token = os.environ.get("CLOUDFLARE_API_TOKEN")
    if not token:
        raise RuntimeError("CLOUDFLARE_API_TOKEN is not set")
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{API}{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        body = error.read().decode(errors="replace")
        raise RuntimeError(f"Cloudflare API returned {error.code}: {body}") from error
    if not result.get("success"):
        raise RuntimeError(f"Cloudflare API rejected request: {result.get('errors')}")
    return result


def upsert(zone_id: str, record_type: str, name: str, content: str) -> None:
    query = urllib.parse.urlencode({"type": record_type, "name": name})
    existing = request("GET", f"/zones/{zone_id}/dns_records?{query}")["result"]
    payload = {
        "type": record_type,
        "name": name,
        "content": content,
        "ttl": 300,
        "proxied": False,
        "comment": "Managed by aws-capstone deployment automation",
    }
    if existing:
        record_id = existing[0]["id"]
        request("PUT", f"/zones/{zone_id}/dns_records/{record_id}", payload)
        action = "Updated"
    else:
        request("POST", f"/zones/{zone_id}/dns_records", payload)
        action = "Created"
    print(f"{action} DNS-only {record_type} {name} -> {content}")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("usage: upsert_cloudflare_dns.py ZONE_ID TYPE NAME CONTENT")
    upsert(*sys.argv[1:])

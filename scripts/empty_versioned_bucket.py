#!/usr/bin/env python3
"""Delete all versions and markers from a retained evidence bucket."""

from __future__ import annotations

import sys

import boto3


def empty(profile: str, region: str, bucket: str) -> None:
    session = boto3.Session(profile_name=profile, region_name=region)
    resource = session.resource("s3")
    target = resource.Bucket(bucket)
    target.object_versions.delete()
    target.objects.delete()
    target.delete()
    print(f"Deleted retained bucket {bucket}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: empty_versioned_bucket.py PROFILE REGION BUCKET")
    empty(*sys.argv[1:])

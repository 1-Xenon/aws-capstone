#!/usr/bin/env python3
"""Publish the already-built portal image to Floci's local ECR registry."""

from __future__ import annotations

import argparse
import base64
import os
import subprocess
import sys
from urllib.parse import urlparse

import boto3
from botocore.exceptions import ClientError


def local_registry(repository_uri: str) -> str:
    registry = repository_uri.split("/", 1)[0]
    hostname = urlparse("//" + registry).hostname or ""
    if hostname not in {"127.0.0.1", "localhost", "floci-ecr-registry"} and not (
        hostname.endswith(".localhost")
    ):
        raise RuntimeError("Refusing to publish to a non-local ECR registry")
    return registry


def ecr_client():
    return boto3.client(
        "ecr",
        endpoint_url=os.environ["AWS_ENDPOINT_URL"],
        region_name=os.getenv("AWS_DEFAULT_REGION", "ap-southeast-1"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "testing"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "testing"),
    )


def image_exists(client, repository_name: str, tag: str) -> bool:
    try:
        response = client.describe_images(
            repositoryName=repository_name,
            imageIds=[{"imageTag": tag}],
        )
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") in {
            "ImageNotFoundException",
            "ImageNotFound",
        }:
            return False
        raise
    return any(
        tag in detail.get("imageTags", [])
        for detail in response.get("imageDetails", [])
    )


def publish(
    source_image: str,
    repository_uri: str,
    repository_name: str,
    tag: str,
) -> str:
    registry = local_registry(repository_uri)
    image_uri = f"{repository_uri}:{tag}"
    client = ecr_client()
    if image_exists(client, repository_name, tag):
        return image_uri

    authorization = client.get_authorization_token()["authorizationData"][0]
    username, password = (
        base64.b64decode(authorization["authorizationToken"])
        .decode("utf-8")
        .split(":", 1)
    )
    subprocess.run(
        ["docker", "login", "--username", username, "--password-stdin", registry],
        input=password,
        text=True,
        stdout=sys.stderr,
        check=True,
    )
    subprocess.run(
        ["docker", "image", "inspect", source_image],
        stdout=subprocess.DEVNULL,
        check=True,
    )
    subprocess.run(["docker", "tag", source_image, image_uri], check=True)
    subprocess.run(["docker", "push", image_uri], stdout=sys.stderr, check=True)
    if not image_exists(client, repository_name, tag):
        raise RuntimeError(f"Floci ECR did not index the published tag {image_uri}")
    return image_uri


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--repository-uri", required=True)
    parser.add_argument("--repository-name", required=True)
    parser.add_argument("--tag", required=True)
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    print(
        publish(
            arguments.source,
            arguments.repository_uri,
            arguments.repository_name,
            arguments.tag,
        )
    )

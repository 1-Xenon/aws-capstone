#!/usr/bin/env python3
"""Render an equivalent main template beneath the direct AWS API size limit."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from cfnlint.decode import decode


MAX_TEMPLATE_BODY_BYTES = 51_200


def render(source: Path, destination: Path) -> None:
    template, matches = decode(str(source))
    if matches:
        details = "; ".join(str(match) for match in matches)
        raise ValueError(f"CloudFormation template could not be decoded: {details}")

    # Description is optional metadata. Omitting only this top-level field makes
    # the otherwise identical resource graph fit ValidateTemplate's body limit.
    template.pop("Description", None)
    payload = (json.dumps(template, separators=(",", ":")) + "\n").encode("utf-8")
    if len(payload) > MAX_TEMPLATE_BODY_BYTES:
        raise ValueError(
            "Validation template exceeds the 51200-byte AWS API body limit: "
            f"{len(payload)} bytes"
        )
    destination.write_bytes(payload)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: render_validation_template.py SOURCE DESTINATION")
    render(Path(sys.argv[1]), Path(sys.argv[2]))

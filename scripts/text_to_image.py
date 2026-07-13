#!/usr/bin/env python3
"""Render CLI evidence as a deterministic screenshot-style PNG."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def render(source: Path, destination: Path, title: str) -> None:
    lines = source.read_text(encoding="utf-8").splitlines() or ["(no output)"]
    font = ImageFont.load_default(size=16)
    title_font = ImageFont.load_default(size=19)
    width = min(1800, max(1000, max(len(line) for line in lines) * 9 + 80))
    height = min(2200, 100 + len(lines) * 23)
    image = Image.new("RGB", (width, height), "#101713")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, width, 58), fill="#304b37")
    draw.text((25, 18), title, font=title_font, fill="#f8f7f2")
    y = 78
    for line in lines:
        draw.text((25, y), line[:190], font=font, fill="#dce5de")
        y += 23
        if y > height - 20:
            break
    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("usage: text_to_image.py SOURCE DESTINATION [TITLE]")
    render(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        " ".join(sys.argv[3:]) or "AWS CLI evidence",
    )

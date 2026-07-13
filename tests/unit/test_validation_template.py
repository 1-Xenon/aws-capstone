from __future__ import annotations

import json
from pathlib import Path

from cfnlint.decode import decode

from scripts.render_validation_template import MAX_TEMPLATE_BODY_BYTES, render


ROOT = Path(__file__).parents[2]
SOURCE = ROOT / "infrastructure" / "cloudformation" / "portal.yaml"


def test_validation_copy_preserves_the_complete_resource_graph(tmp_path):
    destination = tmp_path / "portal-validation.json"
    render(SOURCE, destination)

    rendered = json.loads(destination.read_text(encoding="utf-8"))
    source, matches = decode(str(SOURCE))
    assert not matches
    assert len(destination.read_bytes()) <= MAX_TEMPLATE_BODY_BYTES
    assert "Description" not in rendered
    assert rendered["Parameters"] == source["Parameters"]
    assert rendered["Mappings"] == source["Mappings"]
    assert rendered["Resources"] == source["Resources"]
    assert rendered["Outputs"] == source["Outputs"]

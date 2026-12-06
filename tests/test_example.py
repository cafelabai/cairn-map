"""The claims in examples/README.md, checked against a real run."""

import json
from pathlib import Path

import cairn_map

EX = Path(__file__).parent.parent / "examples"


def test_worked_example_matches_its_readme(tmp_path):
    out = tmp_path / "out.json"
    cairn_map.main(["--edges", str(EX / "edges.csv"), "--crosswalk", str(EX / "crosswalk.csv"),
                    "--freelists", str(EX / "freelists.csv"), "-o", str(out), "--iterations", "500"])
    doc = json.loads(out.read_text())
    nodes = {n["term"]: n for n in doc["nodes"]}
    roles = {frozenset((l["source"], l["target"])): l["role"] for l in doc["links"]}

    assert nodes["trust"]["tier"] == nodes["care"]["tier"] == "widely_recalled"
    assert round(nodes["trust"]["smith_s"], 2) == 0.67
    assert nodes["listen"]["tier"] == nodes["kin"]["tier"] == "dialogically_surfaced"
    assert "family" not in nodes
    assert roles[frozenset(("trust", "care"))] == "contested_across_groups"
    assert roles[frozenset(("trust", "money"))] == "epistemic_bridge"
    assert roles[frozenset(("kin", "listen"))] == "local_anchor"
    assert roles[frozenset(("care", "listen"))] == "peripheral_link"
    assert "trust" in nodes["kin"]["absences"]
    assert nodes["kin"]["n_lists"] == 0
    assert nodes["listen"]["written_as"]["hexagons"]["C"] == ["Listening"]
    assert doc["run"]["projection"]["merged_variants"] == {"listen": ["listening"]}

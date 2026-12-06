import json
import re

import pytest
import yaml

import cairn_map
from test_metrics import EDGES, LISTS


def _bundle(tmp_path):
    edges = tmp_path / "edges.csv"
    edges.write_text("group_id,from,to,sign\n" + "\n".join(f"{g},{a},{b},{s}" for g, a, b, s in EDGES)
                     + "\ng3,Trust,Caring,+")
    (tmp_path / "cw.csv").write_text("term,canonical\ncaring,care\n")
    lists = tmp_path / "lists.csv"
    lists.write_text("participant_id,rank,item\n" + "\n".join(
        f"{p},{r},{i}" for p, items in LISTS.items() for r, i in items))
    out = tmp_path / "okf"
    cairn_map.main(["--edges", str(edges), "--crosswalk", str(tmp_path / "cw.csv"), "--freelists", str(lists),
                    "-o", str(tmp_path / "out.json"), "--iterations", "20"])
    cairn_map.main(["--edges", str(edges), "--crosswalk", str(tmp_path / "cw.csv"), "--freelists", str(lists),
                    "--format", "okf", "-o", str(out), "--iterations", "20"])
    return out, json.loads((tmp_path / "out.json").read_text())


def _frontmatter(path):
    text = path.read_text()
    assert text.startswith("---\n"), path
    return yaml.safe_load(text.split("---\n")[1]), text


def test_okf_bundle_is_valid_and_complete(tmp_path):
    out, doc = _bundle(tmp_path)
    index, _ = _frontmatter(out / "index.md")
    assert index == {"okf_version": "0.2"}
    assert (out / "log.md").read_text().startswith("# Directory Update Log\n\n## ")

    concepts = sorted((out / "concepts").glob("*.md"))
    assert len(concepts) == doc["run"]["n_terms"]
    for path in [out / "semantic-map.md", *concepts]:
        fm, text = _frontmatter(path)
        assert fm["type"] and fm["status"] == "draft" and "verified" not in fm
        for target in re.findall(r"\]\((/[^)]+)\)", text):  # every bundle-root link resolves
            assert (out / target.lstrip("/")).exists(), (path.name, target)

    smap, _ = _frontmatter(out / "semantic-map.md")
    assert len(smap["connections"]) == len(doc["links"])  # uncapped
    assert all(0 < c["connection_score"] <= 1 for c in smap["connections"])
    trust, text = _frontmatter(out / "concepts" / "trust.md")
    assert trust["salience_score"]["method"] == "smith-s"
    assert "[care](/concepts/care.md)" in text


def test_concept_body_shows_wordings_and_leaves_meaning_to_the_groups(tmp_path):
    out, doc = _bundle(tmp_path)
    care_node = next(n for n in doc["nodes"] if n["term"] == "care")
    assert care_node["n_lists"] == 2
    assert care_node["written_as"]["hexagons"]["g3"] == ["Caring", "care"]
    assert care_node["written_as"]["free_lists"] == {"care": 2}

    care, text = _frontmatter(out / "concepts" / "care.md")
    assert care["shared_understanding"] == {"status": "not-written", "authored_by": None}
    assert text.index("# Shared understanding") < text.index("## Fencing") < text.index("## Validating") \
        < text.index("# As written") < text.index("# Connections")
    assert "verified" not in care  # Validating is body text for the groups; cairn-map never verifies
    assert "_When does “care” apply, and when doesn't it?" in text
    assert "“Caring” (group g3)" in text
    assert "“caring” was merged into this term by the researcher's crosswalk." in text
    assert "named in 2 of 3 lists, written “care”." in text
    index = (out / "index.md").read_text()
    assert "## Reviewing and editing" in index
    assert "Haina, X. (2026). *SemanticForge*" in index


def test_okf_refuses_non_empty_directory(tmp_path):
    (tmp_path / "okf").mkdir()
    (tmp_path / "okf" / "keep.md").write_text("mine")
    with pytest.raises(SystemExit):
        _bundle(tmp_path)
    assert (tmp_path / "okf" / "keep.md").read_text() == "mine"

import json

import networkx as nx
import pytest

import cairn_map
from cairn_map import metrics, readers

# All fixtures are synthetic: no participant data belongs in this repo.


def test_smith_s_hand_computed():
    lists = {"p1": [(1, "A"), (2, "B"), (3, "C")], "p2": [(1, "B"), (2, "A")], "p3": [(1, "A")]}
    s = metrics.smith_s(lists, {})
    assert s["a"] == pytest.approx((1 + 1 / 2 + 1) / 3)
    assert s["b"] == pytest.approx((2 / 3 + 1) / 3)
    assert s["c"] == pytest.approx((1 / 3) / 3)


def _provenance(tmp_path, bundles, raw_edges):
    path = tmp_path / "export.json"
    path.write_text(json.dumps({"format": "apiary-hive-provenance", "contributors": [],
                                "bundles": bundles, "raw_edges": raw_edges}))
    return path


def test_bundle_crosswalk_maps_variants_and_drops_rejected(tmp_path):
    path = _provenance(tmp_path, [
        {"anchor": "care", "label": " Care Work ", "members": ["care", "Caring"], "decision": "accept"},
        {"anchor": "power", "label": None, "members": ["power"], "decision": "reject"},
        {"anchor": "trust", "label": None, "members": ["trust", "trusting"], "decision": None},
    ], [
        {"from": "trust", "to": "caring", "effect": 1, "contributor_id": "g1"},
        {"from": "power", "to": "trust", "effect": 1, "contributor_id": "g1"},
    ])
    edges, crosswalk, meta = readers.read_provenance(path)
    assert meta["merges_upstream"] is False
    lists = {"p1": [(1, "CARING"), (2, "Power"), (3, "trusting")]}
    s = metrics.smith_s(lists, crosswalk)
    assert set(s) == {"care work", "trust"}
    per_group, _, _ = metrics.group_edges(edges, crosswalk)
    assert per_group == {"g1": {("care work", "trust"): {1}}}


def test_flow_runs_per_component():
    pairs = {p: {"n_groups": 1, "+": 1, "-": 0, "unlabeled": 0}
             for p in [("a", "b"), ("a", "c"), ("b", "c"), ("x", "y"), ("x", "z"), ("y", "z"), ("m", "n")]}
    flow, _ = metrics.structure(pairs)
    assert flow[("a", "b")] == pytest.approx(flow[("x", "y")])
    assert flow[("m", "n")] == 1.0


def test_neighborhood_overlap_known_graph():
    G = nx.Graph([("a", "b"), ("a", "c"), ("b", "c"), ("b", "d")])
    assert metrics.neighborhood_overlap(G, "a", "b") == pytest.approx(1 / 2)
    assert metrics.neighborhood_overlap(G, "a", "c") == pytest.approx(1.0)
    assert metrics.neighborhood_overlap(G, "b", "d") == 0.0


def test_role_precedence_gives_one_role():
    # qualifies for bedrock (high overlap, high flow, both high S) and catalytic (high flow, a low-S end)
    assert metrics.role_for(None, True, False, True, False, True, True) == "bedrock_consensus"
    # low overlap + high flow + low-S end: bridge outranks catalytic
    assert metrics.role_for(None, True, False, False, True, False, True) == "epistemic_bridge"
    assert metrics.role_for("contested_across_groups", True, False, True, False, True, True) == "contested_across_groups"


def _contest(edges, crosswalk):
    per_group, raw, _ = metrics.group_edges(edges, crosswalk)
    pairs = metrics.consolidate(per_group)
    return {p: metrics.contest_of(d, raw[p]) for p, d in pairs.items()}


def test_contested_vs_contested_by_bundling():
    same_pair = [("g1", "trust", "care", 1), ("g2", "care", "trust", -1)]
    assert _contest(same_pair, {}) == {("care", "trust"): "contested_across_groups"}
    merged = [("g1", "trust", "care", 1), ("g2", "trust", "caring", -1)]
    assert _contest(merged, {"caring": "care"}) == {("care", "trust"): "contested_by_bundling"}


def test_unlabeled_never_contested_and_not_a_vote():
    edges = [("g1", "a", "b", 0), ("g2", "a", "b", 1), ("g3", "c", "d", 0), ("g4", "c", "d", 0)]
    per_group, raw, _ = metrics.group_edges(edges, {})
    pairs = metrics.consolidate(per_group)
    assert pairs[("a", "b")] == {"n_groups": 2, "+": 1, "-": 0, "unlabeled": 1}
    assert metrics.sign_of(pairs[("a", "b")]) == "+"
    assert metrics.sign_of(pairs[("c", "d")]) is None
    assert all(metrics.contest_of(d, raw[p]) is None for p, d in pairs.items())


EDGES = [
    ("g1", "trust", "care", 1), ("g1", "care", "power", -1), ("g1", "trust", "power", 0), ("g1", "power", "voice", 1),
    ("g2", "trust", "care", 1), ("g2", "care", "voice", 1), ("g2", "voice", "land", 0),
    ("g3", "trust", "land", -1), ("g3", "land", "care", 1), ("g3", "care", "kin", 1),
]
LISTS = {"p1": [(1, "trust"), (2, "care"), (3, "land")], "p2": [(1, "care"), (2, "trust")],
         "p3": [(1, "trust"), (2, "money")]}


def test_null_model_deterministic_for_seed():
    a = metrics.run(EDGES, {}, LISTS, n_iter=50, seed=7)["nodes"]
    b = metrics.run(EDGES, {}, LISTS, n_iter=50, seed=7)["nodes"]
    c = metrics.run(EDGES, {}, LISTS, n_iter=50, seed=8)["nodes"]
    assert a == b
    assert a != c


def test_cli_end_to_end(tmp_path):
    edges = tmp_path / "edges.csv"
    edges.write_text("group_id,from,to,sign\n" + "\n".join(f"{g},{a},{b},{s}" for g, a, b, s in EDGES))
    lists = tmp_path / "lists.csv"
    lists.write_text("participant_id,rank,item\n" + "\n".join(
        f"{p},{r},{i}" for p, items in LISTS.items() for r, i in items))
    out = tmp_path / "out.json"
    cairn_map.main(["--edges", str(edges), "--freelists", str(lists), "-o", str(out), "--iterations", "20"])
    doc = json.loads(out.read_text())
    assert doc["run"]["n_groups"] == 3 and doc["run"]["n_lists"] == 3
    kin = next(n for n in doc["nodes"] if n["term"] == "kin")
    assert kin["tier"] == "dialogically_surfaced" and kin["smith_s"] is None
    assert all(n["role"] in metrics.ROLES for node in doc["nodes"] for n in node["neighbors"])
    assert doc["run"]["projection"]["direction"] == "all edges treated as undirected"
    assert {g["group_id"] for g in doc["groups"]} == {"g1", "g2", "g3"}


def test_projection_reports_what_consolidation_changed():
    crosswalk = {"caring": "care", "power": None}
    edges = [("g1", "trust", "Caring", 1), ("g1", "trust", "care", 1), ("g1", "care", "caring", 0),
             ("g2", "power", "trust", -1), ("g2", "trust", "care", 1)]
    lists = {"p1": [(1, "care"), (2, "caring"), (3, "power")], "p2": [(1, "trust")]}
    out = metrics.run(edges, crosswalk, lists, meta={"directed_groups": ["g2"], "weighted_edges": 3}, n_iter=5)
    proj = out["projection"]
    assert proj["merged_variants"] == {"care": ["caring"]}
    assert proj["dropped_terms"] == ["power"]
    assert proj["edges_dropped"] == {"rejected_term": 1, "self_loop_after_merge": 1}
    assert proj["edges_collapsed_within_group"] == 1  # g1 drew trust–caring and trust–care
    assert proj["freelist_items_dropped"] == 1 and proj["freelist_items_collapsed"] == 1
    assert proj["directed_groups"] == ["g2"] and proj["edge_weights_ignored"] == 3


def test_per_group_maps_trace_back_to_what_was_drawn():
    out = metrics.run([("g1", "trust", "Caring", 1), ("g1", "trust", "care", -1), ("g2", "care", "trust", 1)],
                      {"caring": "care"}, {"p1": [(1, "trust")]}, n_iter=5)
    g1 = next(g for g in out["groups"] if g["group_id"] == "g1")
    edge = g1["edges"][0]
    assert (edge["from"], edge["to"], edge["sign"]) == ("care", "trust", "±")
    assert edge["drawn_as"] == [{"from": "trust", "to": "Caring", "sign": "+"},
                                {"from": "trust", "to": "care", "sign": "-"}]
    trust = next(n for n in out["nodes"] if n["term"] == "trust")
    assert trust["neighbors"][0]["groups"] == ["g1", "g2"]


def test_merge_crosswalks_bundles_win_and_targets_follow_apiary():
    bundles = {"listening": "listen", "power": None}
    extra = {"active listening": "listening", "caring": "care", "power": "control", "listening": "listen"}
    merged, sources, overridden = readers.merge_crosswalks(bundles, extra)
    assert merged["active listening"] == "listen"  # target "listening" follows Apiary's merge
    assert merged["caring"] == "care" and merged["power"] is None
    assert sources == {"listening": "apiary_bundles", "power": "apiary_bundles",
                       "active listening": "crosswalk", "caring": "crosswalk"}
    assert overridden == [{"term": "power", "bundle": None, "crosswalk": "control"}]  # same value: no conflict


def test_hive_with_crosswalk_maps_freelist_wording(tmp_path, capsys):
    hive = _provenance(tmp_path, [
        {"anchor": "listen", "label": "", "members": ["listen", "Listening"], "decision": "accept"},
        {"anchor": "power", "members": ["power"], "decision": "reject"},
    ], [{"from": a, "to": b, "effect": s, "contributor_id": g} for g, a, b, s in [*EDGES, ("g2", "trust", "Listening", 1)]])
    (tmp_path / "xw.csv").write_text("term,canonical\nactive listening,listening\nPower,control\n")
    (tmp_path / "lists.csv").write_text(
        "participant_id,rank,item\np1,1,active listening\np1,2,trust\np2,1,trust\np2,2,Listening\n")
    out = tmp_path / "out.json"
    cairn_map.main(["--hive", str(hive), "--crosswalk", str(tmp_path / "xw.csv"),
                    "--freelists", str(tmp_path / "lists.csv"), "-o", str(out), "--iterations", "5"])
    doc = json.loads(out.read_text())
    listen = next(n for n in doc["nodes"] if n["term"] == "listen")
    assert listen["smith_s"] == pytest.approx((1 + 1 / 2) / 2)  # both wordings now count for listen
    proj = doc["run"]["projection"]
    assert proj["merge_sources"] == {"active listening": "crosswalk", "listening": "apiary_bundles",
                                     "power": "apiary_bundles"}
    assert proj["crosswalk_overridden"] == [{"term": "power", "bundle": None, "crosswalk": "control"}]
    assert "keeping Apiary's decision" in capsys.readouterr().err

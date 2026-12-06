"""Consolidated-graph metrics: Smith's S, edge flow, neighborhood overlap, null model, roles."""

import random
from collections import Counter
from statistics import mean, pstdev

import networkx as nx
import numpy as np

from .readers import fingerprint_term

ROLES = [
    "contested_across_groups",
    "contested_by_bundling",
    "bedrock_consensus",
    "epistemic_bridge",
    "catalytic_link",
    "local_anchor",
    "peripheral_link",
]


def canonical(term, crosswalk):
    """Canonical fingerprint for a raw term, or None if its bundle was rejected."""
    f = fingerprint_term(term)
    return crosswalk.get(f, f)


# --- graph -----------------------------------------------------------------

SIGN_LABEL = {1: "+", -1: "-", 0: None}


def group_edges(edges, crosswalk):
    """-> per_group {group: {pair: {signs}}}, raw {pair: {raw_pair: {labeled signs}}},
    sources {group: {pair: [raw edges as drawn]}}.

    Pairs are sorted tuples (undirected). Self-loops created by bundling are dropped.
    """
    per_group, raw, sources = {}, {}, {}
    for group, a, b, sign in edges:
        ca, cb = canonical(a, crosswalk), canonical(b, crosswalk)
        if ca is None or cb is None or ca == cb:
            continue
        pair = tuple(sorted((ca, cb)))
        per_group.setdefault(group, {}).setdefault(pair, set()).add(sign)
        sources.setdefault(group, {}).setdefault(pair, []).append(
            {"from": a.strip(), "to": b.strip(), "sign": SIGN_LABEL[sign]})
        raw_pair = tuple(sorted((fingerprint_term(a), fingerprint_term(b))))
        labeled = raw.setdefault(pair, {}).setdefault(raw_pair, set())
        if sign:
            labeled.add(sign)
    return per_group, raw, sources


def consolidate(per_group):
    """-> {pair: {"n_groups", "+", "-", "unlabeled"}}, votes counted once per group."""
    pairs = {}
    for group_pairs in per_group.values():
        for pair, signs in group_pairs.items():
            d = pairs.setdefault(pair, {"n_groups": 0, "+": 0, "-": 0, "unlabeled": 0})
            d["n_groups"] += 1
            d["+"] += 1 in signs
            d["-"] += -1 in signs
            d["unlabeled"] += not (signs - {0})
    return pairs


def sign_of(d):
    if not (d["+"] or d["-"]):
        return None  # unlabeled-only
    return "+" if d["+"] > d["-"] else "-" if d["-"] > d["+"] else "±"


def group_sign(signs):
    """One group's sign for a pair; '±' when bundling merged its + and − edges."""
    labeled = signs - {0}
    return "±" if len(labeled) == 2 else SIGN_LABEL[labeled.pop()] if labeled else None


# --- Smith's S -------------------------------------------------------------

def smith_s(lists, crosswalk):
    """S_j = (1/N) * sum over lists containing j of (L_i - r_ij + 1) / L_i."""
    totals = {}
    for items in lists.values():
        length, seen = len(items), set()
        for rank, item in sorted(items):
            term = canonical(item, crosswalk)
            # ponytail: two variants bundled into one term in the same list count once, at the better rank
            if term is None or term in seen:
                continue
            seen.add(term)
            totals[term] = totals.get(term, 0.0) + (length - rank + 1) / length
    return {t: v / len(lists) for t, v in totals.items()}


# --- edge metrics ------------------------------------------------------------

def neighborhood_overlap(G, a, b):
    """Onnela et al. 2007: |N(a) ∩ N(b)| / (|N(a) ∪ N(b)| - 2); 0 when undefined."""
    na, nb = set(G[a]), set(G[b])
    denom = len(na | nb) - 2
    return len(na & nb) / denom if denom > 0 else 0.0


def structure(pairs, flow_sign="magnitude"):
    """-> (flow, overlap), each {pair: value}, for a consolidated pair dict."""
    G = nx.Graph()
    for (a, b), d in pairs.items():
        G.add_edge(a, b, weight=d["n_groups"])
    overlap = {p: neighborhood_overlap(G, *p) for p in pairs}

    if flow_sign == "magnitude":
        F = G
    elif flow_sign == "positive_only":
        F = G.edge_subgraph([p for p, d in pairs.items() if sign_of(d) == "+"])
    else:
        raise ValueError(f"flow_sign must be 'magnitude' or 'positive_only', not {flow_sign!r}")

    flow = dict.fromkeys(pairs, 0.0)  # edges left out by positive_only carry no flow
    for nodes in nx.connected_components(F):  # current flow needs a connected graph
        H = F.subgraph(nodes)
        if len(H) == 2:  # networkx divides by zero here; a lone edge carries all its current
            flow[tuple(sorted(nodes))] = 1.0
            continue
        for (u, v), c in nx.edge_current_flow_betweenness_centrality(H, weight="weight").items():
            flow[tuple(sorted((u, v)))] = c
    return flow, overlap


# --- null model ----------------------------------------------------------------

def null_z(per_group, observed, n_iter=1000, seed=0, flow_sign="magnitude"):
    """Permute node labels within each group's own graph, re-consolidate, recompute.

    observed = (flow, overlap). Returns {pair: (flow_z, overlap_z)}; z is None when the
    null has no spread. A pair absent from a shuffled hive scores 0 on both.
    """
    rng = random.Random(seed)
    samples = {p: ([], []) for p in observed[0]}
    for _ in range(n_iter):
        shuffled = {}
        for group, group_pairs in per_group.items():
            nodes = sorted({t for p in group_pairs for t in p})
            perm = dict(zip(nodes, rng.sample(nodes, len(nodes))))
            shuffled[group] = {tuple(sorted((perm[a], perm[b]))): s for (a, b), s in group_pairs.items()}
        flow, overlap = structure(consolidate(shuffled), flow_sign)
        for p, (fs, os_) in samples.items():
            fs.append(flow.get(p, 0.0))
            os_.append(overlap.get(p, 0.0))

    def z(x, xs):
        sd = pstdev(xs)
        return round((x - mean(xs)) / sd, 2) if sd > 0 else None

    return {p: (z(observed[0][p], fs), z(observed[1][p], os_)) for p, (fs, os_) in samples.items()}


# --- roles and tiers -----------------------------------------------------------

def role_for(contest, high_flow, low_flow, high_overlap, low_overlap, both_high_s, any_low_s):
    """One role per edge, first match wins (precedence order of ROLES)."""
    if contest:
        return contest
    if high_overlap and high_flow and both_high_s:
        return "bedrock_consensus"
    if low_overlap and high_flow:
        return "epistemic_bridge"
    if high_flow and any_low_s:
        return "catalytic_link"
    if high_overlap and low_flow:
        return "local_anchor"
    return "peripheral_link"


def contest_of(d, raw_pairs):
    if not (d["+"] and d["-"]):
        return None
    # Opposite signs on the very same raw pair = the groups disagree. Otherwise the
    # disagreement only exists because bundling merged different pairs together.
    if any({1, -1} <= signs for signs in raw_pairs.values()):
        return "contested_across_groups"
    return "contested_by_bundling"


def tier_of(term, s, high, low):
    if term not in s:
        return "dialogically_surfaced"
    if s[term] >= high:
        return "widely_recalled"
    if s[term] <= low:
        return "emergent_or_niche"
    return "established_practice"


def pct_rank(value, values):
    return round(100 * sum(v <= value for v in values) / len(values))


# --- projection ------------------------------------------------------------------

PROJECTION_STATEMENT = (
    "Each group's map was merged into one undirected graph of canonical terms, and roles were "
    "computed on that merged graph. This block lists what the merge dropped or changed; "
    "`groups` keeps each map as the group drew it."
)


def projection(edges, crosswalk, lists, sources, pairs, s, graph_terms, meta, flow_sign, hidden):
    """What consolidation dropped or changed, so the transformation stays inspectable."""
    merged, dropped, decided_by = {}, set(), {}
    merge_from = meta.get("merge_sources", {})

    def seen(term):
        f, c = fingerprint_term(term), canonical(term, crosswalk)
        if c is None:
            dropped.add(f)
        elif c != f:
            merged.setdefault(c, set()).add(f)
        if c != f:  # who decided this merge or drop: the group process (Apiary) or the researcher (crosswalk)
            decided_by[f] = merge_from.get(f, "crosswalk")
        return c

    edges_dropped = {"rejected_term": 0, "self_loop_after_merge": 0}
    for _, a, b, _ in edges:
        ca, cb = seen(a), seen(b)
        if ca is None or cb is None:
            edges_dropped["rejected_term"] += 1
        elif ca == cb:
            edges_dropped["self_loop_after_merge"] += 1

    items_dropped = items_collapsed = 0
    for items in lists.values():
        in_list = set()
        for _, item in items:
            c = seen(item)
            if c is None:
                items_dropped += 1
            elif c in in_list:
                items_collapsed += 1
            in_list.add(c)

    return {
        "statement": PROJECTION_STATEMENT,
        "direction": "all edges treated as undirected",
        "directed_groups": meta.get("directed_groups", []),
        "edge_weights_ignored": meta.get("weighted_edges", 0),
        "consensus_weight": "number of groups drawing the pair",
        "merged_variants": ("applied before export; not recoverable" if meta.get("merges_upstream")
                            else {c: sorted(v) for c, v in sorted(merged.items())}),
        "dropped_terms": sorted(dropped),
        "merge_sources": dict(sorted(decided_by.items())),
        "crosswalk_overridden": meta.get("crosswalk_overridden", []),
        "edges_dropped": edges_dropped,
        "edges_collapsed_within_group": sum(len(v) - 1 for g in sources.values() for v in g.values()),
        "edges_excluded_from_flow": (sum(sign_of(d) != "+" for d in pairs.values())
                                     if flow_sign == "positive_only" else 0),
        "freelist_items_dropped": items_dropped,
        "freelist_items_collapsed": items_collapsed,
        "hive_only_terms": sum(t not in s for t in graph_terms),
        "freelist_only_terms": sum(t not in graph_terms for t in s),
        "neighbors_hidden_by_cap": hidden,
        "border_notes": "not in input",
    }


# --- pipeline ------------------------------------------------------------------

def run(edges, crosswalk, lists, *, meta=None, n_iter=1000, seed=0, flow_sign="magnitude",
        high_pct=75, low_pct=25, max_neighbors=8):
    """-> {"stats", "projection", "nodes", "links", "groups"}"""
    if not lists:
        raise ValueError("no free-lists")
    per_group, raw, sources = group_edges(edges, crosswalk)
    pairs = consolidate(per_group)
    if not pairs:
        raise ValueError("no edges left after canonicalization")
    drawn_by = {p: sorted(g for g in per_group if p in per_group[g]) for p in pairs}

    s = smith_s(lists, crosswalk)
    s_high, s_low = np.percentile(list(s.values()), [high_pct, low_pct])
    tier = {t: tier_of(t, s, s_high, s_low) for p in pairs for t in p}
    high_s_terms = sorted(t for t in s if s[t] >= s_high)

    flow, overlap = structure(pairs, flow_sign)
    zs = null_z(per_group, (flow, overlap), n_iter, seed, flow_sign)
    fv, ov = list(flow.values()), list(overlap.values())
    f_high, f_low = np.percentile(fv, [high_pct, low_pct])
    o_high, o_low = np.percentile(ov, [high_pct, low_pct])

    neighbors, links = {t: [] for t in tier}, []
    for pair, d in sorted(pairs.items()):
        a, b = pair
        contest = contest_of(d, raw[pair])
        role = role_for(
            contest,
            flow[pair] >= f_high, flow[pair] <= f_low,
            overlap[pair] >= o_high, overlap[pair] <= o_low,
            tier[a] == tier[b] == "widely_recalled",
            {tier[a], tier[b]} & {"emergent_or_niche", "dialogically_surfaced"},
        )
        entry = {
            "role": role,
            "sign": sign_of(d),
            "sign_votes": {"+": d["+"], "-": d["-"], "unlabeled": d["unlabeled"]},
            "n_groups": d["n_groups"],
            "groups": drawn_by[pair],  # trace back to each group's own map under `groups`
            "group_signs": {g: group_sign(per_group[g][pair]) for g in drawn_by[pair]},
            "flow_pct": pct_rank(flow[pair], fv),
            "overlap_pct": pct_rank(overlap[pair], ov),
            "flow_z": zs[pair][0],
            "overlap_z": zs[pair][1],
            "notes": [],  # border notes: not exported by Apiary yet
        }
        if contest == "contested_by_bundling":
            entry["review_bundles"] = sorted({canonical(t, crosswalk) for rp in raw[pair] for t in rp
                                              if canonical(t, crosswalk) != t})
        links.append({"source": a, "target": b, **entry})
        neighbors[a].append({"term": b, **entry, "_flow": flow[pair]})
        neighbors[b].append({"term": a, **entry, "_flow": flow[pair]})

    # How each term was actually written: per group on hexagons (edges that survived), and by list in free-lists.
    hexagons = {t: {} for t in tier}
    for g, group_pairs in sources.items():
        for drawn in group_pairs.values():
            for e in drawn:
                for w in (e["from"], e["to"]):
                    hexagons[canonical(w, crosswalk)].setdefault(g, set()).add(w)
    spellings, n_lists = {t: Counter() for t in tier}, Counter()
    for items in lists.values():
        in_list = {item.strip(): canonical(item, crosswalk) for _, item in items}
        spellings_here = {(c, w) for w, c in in_list.items() if c in spellings}
        for c, w in spellings_here:
            spellings[c][w] += 1
        n_lists.update({c for c, _ in spellings_here})

    nodes, hidden = [], 0
    for term in sorted(tier):
        ranked = sorted(neighbors[term], key=lambda n: (ROLES.index(n["role"]), -n["_flow"], n["term"]))
        hidden += max(0, len(ranked) - max_neighbors)
        linked = {n["term"] for n in ranked}
        nodes.append({
            "term": term,
            "tier": tier[term],
            "smith_s": round(s[term], 4) if term in s else None,
            "n_lists": n_lists[term],
            "written_as": {"hexagons": {g: sorted(w) for g, w in sorted(hexagons[term].items())},
                           "free_lists": dict(sorted(spellings[term].items()))},
            "neighbors": [{k: v for k, v in n.items() if k != "_flow"} for n in ranked[:max_neighbors]],
            "absences": [t for t in high_s_terms if t != term and t not in linked],
        })

    # ponytail: no per-group flow/overlap — within one hive they're fixed by tile layout (see null model)
    groups = [{
        "group_id": g,
        "n_edges": len(per_group[g]),
        "edges": [{"from": a, "to": b, "sign": group_sign(per_group[g][(a, b)]), "drawn_as": sources[g][(a, b)]}
                  for a, b in sorted(per_group[g])],
    } for g in sorted(per_group)]

    return {
        "stats": {"n_groups": len(per_group), "n_lists": len(lists), "n_terms": len(tier), "n_edges": len(pairs)},
        "projection": projection(edges, crosswalk, lists, sources, pairs, s, set(tier), meta or {}, flow_sign, hidden),
        "nodes": nodes,
        "links": links,  # every consolidated link, uncapped
        "groups": groups,
    }

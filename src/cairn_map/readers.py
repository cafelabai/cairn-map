"""Input readers. Every source becomes the same two things:

- edges: list of (group_id, from_term, to_term, sign), raw terms, sign in {1, -1, 0}
- crosswalk: {fingerprint(term): canonical fingerprint, or None if the term is dropped}

Free-lists become {participant_id: [(rank, raw_item), ...]}.
"""

import csv
import json
import sys
import unicodedata


def fingerprint_term(term: str) -> str:
    # Same rule Apiary Hive uses, so hive terms and free-list items line up.
    return " ".join(unicodedata.normalize("NFKC", str(term)).lower().split())


def normalize_sign(value) -> int:
    """+1 / -1 only for an explicit sign; anything else (blank, 0, NaN) is unlabeled (0)."""
    s = "" if value is None else str(value).strip()
    if s in ("+", "+1", "1", "1.0", "+1.0"):
        return 1
    if s in ("-", "-1", "-1.0"):
        return -1
    return 0


def _rows(path, required):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = set(required) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: missing column(s) {', '.join(sorted(missing))}")
        return list(reader)


def read_provenance(path):
    """Apiary Hive provenance export (`format: apiary-hive-provenance`).

    Uses raw_edges + bundles rather than recoded_edges: the recoding is reproduced
    here (same rules as Apiary), and keeping the raw pairs is what lets us tell
    contested_across_groups from contested_by_bundling.
    """
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if doc.get("format") != "apiary-hive-provenance":
        raise ValueError(f"{path}: not an apiary-hive-provenance export")

    directed = [str(c.get("id")) for c in doc.get("contributors", []) if c.get("directed")]
    if directed:
        print(f"warning: treating directed contributor(s) as undirected: {', '.join(directed)}", file=sys.stderr)

    crosswalk = {}
    bundles = doc.get("bundles", [])
    for b in bundles:  # accept or no decision -> label || anchor; later bundles win, as in Apiary
        if b.get("decision") in (None, "accept"):
            name = fingerprint_term((b.get("label") or "").strip() or b["anchor"])
            for m in b.get("members", []):
                crosswalk[fingerprint_term(m)] = name
    for b in bundles:  # reject drops the members entirely (wins over any remap)
        if b.get("decision") == "reject":
            for m in b.get("members", []):
                crosswalk[fingerprint_term(m)] = None

    raw = doc.get("raw_edges")
    merges_upstream = not raw
    if merges_upstream:  # older exports: fall back to the already-recoded edges
        raw, crosswalk = doc.get("recoded_edges", []), {}
    raw = [e for e in raw if e.get("from") and e.get("to")]
    edges = [(str(e.get("contributor_id", "")), e["from"], e["to"], normalize_sign(e.get("effect"))) for e in raw]
    meta = {"directed_groups": directed, "weighted_edges": _n_weighted(e.get("weight") for e in raw),
            "merges_upstream": merges_upstream}
    return edges, crosswalk, meta


def _n_weighted(weights):
    """Edges whose weight says something beyond 'drawn' (anything but blank or 1)."""
    return sum(str(w).strip() not in ("", "None", "1", "1.0") for w in weights)


def read_edges_csv(path):
    """Neutral edge list: group_id, from, to[, sign]. -> (edges, meta)"""
    rows = [r for r in _rows(path, ["group_id", "from", "to"]) if r["from"].strip() and r["to"].strip()]
    edges = [(r["group_id"], r["from"], r["to"], normalize_sign(r.get("sign"))) for r in rows]
    return edges, {"weighted_edges": _n_weighted(r.get("weight", "") for r in rows)}


def read_crosswalk_csv(path):
    """term, canonical — a blank canonical drops the term."""
    return {fingerprint_term(r["term"]): (fingerprint_term(r["canonical"]) if r["canonical"].strip() else None)
            for r in _rows(path, ["term", "canonical"])}


def merge_crosswalks(bundles, extra):
    """Add a researcher's crosswalk to Apiary's bundle decisions.

    Bundles win wherever they cover a term; the extra entries only fill in terms the
    bundles say nothing about (in practice, free-list wordings). A target that Apiary
    itself remapped or rejected follows Apiary's decision.
    -> (crosswalk, sources {term: "apiary_bundles" | "crosswalk"}, overridden [{term, bundle, crosswalk}])
    """
    merged, sources, overridden = dict(bundles), dict.fromkeys(bundles, "apiary_bundles"), []
    for term, target in extra.items():
        if term in bundles:
            if bundles[term] != target:
                overridden.append({"term": term, "bundle": bundles[term], "crosswalk": target})
            continue
        merged[term] = None if target is None else bundles.get(target, target)
        sources[term] = "crosswalk"
    return merged, sources, overridden


def read_freelists(path):
    """participant_id, rank, item — rank 1 = first recalled."""
    lists = {}
    for i, r in enumerate(_rows(path, ["participant_id", "rank", "item"]), start=2):
        try:
            rank = int(r["rank"])
        except ValueError:
            raise ValueError(f"{path}: line {i}: rank {r['rank']!r} is not an integer") from None
        if r["item"].strip():
            lists.setdefault(r["participant_id"], []).append((rank, r["item"]))
    return lists

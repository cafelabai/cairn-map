"""cairn-map: semantic roles for terms in consolidated hexagonal knowledge maps."""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from importlib.metadata import version

from . import metrics, okf, rdf, readers


def _sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main(argv=None):
    p = argparse.ArgumentParser(prog="cairn-map", description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--hive", help="Apiary Hive provenance export (.json)")
    src.add_argument("--edges", help="edge list CSV: group_id,from,to[,sign]")
    p.add_argument("--crosswalk", help="CSV term,canonical (blank canonical drops the term); with --hive, "
                                       "Apiary's bundle decisions win and this fills in the rest, e.g. free-list wordings")
    p.add_argument("--freelists", required=True, help="free-list CSV: participant_id,rank,item")
    p.add_argument("-f", "--format", choices=["json", "okf", "turtle", "jsonld"], default="json",
                   help="json (default); okf: Open Knowledge Format bundle (-o is a new or empty directory); "
                        "turtle or jsonld: RDF")
    p.add_argument("-o", "--output", help="output file, or directory for okf (default: stdout)")
    p.add_argument("--base-iri", default=rdf.DEFAULT_BASE,
                   help=f"turtle/jsonld: namespace for this map's terms and connections (default {rdf.DEFAULT_BASE})")
    p.add_argument("--iterations", type=int, default=1000, help="null-model iterations (default 1000)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--flow-sign", choices=["magnitude", "positive_only"], default="magnitude")
    p.add_argument("--high", type=float, default=75, help="high percentile threshold (default 75)")
    p.add_argument("--low", type=float, default=25, help="low percentile threshold (default 25)")
    p.add_argument("--max-neighbors", type=int, default=8)
    args = p.parse_args(argv)
    if args.format == "okf" and not args.output:
        p.error("--format okf needs -o DIR")

    try:
        if args.hive:
            edges, crosswalk, meta = readers.read_provenance(args.hive)
        else:
            (edges, meta), crosswalk = readers.read_edges_csv(args.edges), {}
        extra = readers.read_crosswalk_csv(args.crosswalk) if args.crosswalk else {}
        crosswalk, meta["merge_sources"], meta["crosswalk_overridden"] = readers.merge_crosswalks(crosswalk, extra)
        for o in meta["crosswalk_overridden"]:
            print(f"warning: crosswalk maps {o['term']!r} to {o['crosswalk']!r}, but Apiary's bundles map it to "
                  f"{o['bundle']!r}; keeping Apiary's decision", file=sys.stderr)
        lists = readers.read_freelists(args.freelists)
        params = {"iterations": args.iterations, "seed": args.seed, "flow_sign": args.flow_sign,
                  "high_pct": args.high, "low_pct": args.low, "max_neighbors": args.max_neighbors}
        result = metrics.run(edges, crosswalk, lists, meta=meta, n_iter=args.iterations, seed=args.seed,
                             flow_sign=args.flow_sign, high_pct=args.high, low_pct=args.low,
                             max_neighbors=args.max_neighbors)
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f"cairn-map: {e}")

    inputs = {k: v for k, v in [("hive", args.hive), ("edges", args.edges), ("crosswalk", args.crosswalk),
                                ("freelists", args.freelists)] if v}
    out = {
        "run": {
            "tool": "cairn-map",
            "version": version("cairn-map"),
            "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "inputs": {k: {"path": v, "sha256": _sha256(v)} for k, v in inputs.items()},
            "params": params,
            **result["stats"],
            "projection": result["projection"],
        },
        "nodes": result["nodes"],
        "links": result["links"],
        "groups": result["groups"],
    }
    try:
        if args.format == "okf":
            okf.write_okf(args.output, out)
            return
        if args.format == "json":
            text = json.dumps(out, indent=2, ensure_ascii=False)
        else:
            triples = rdf.triples(out, args.base_iri)
            text = rdf.to_turtle(triples) if args.format == "turtle" else rdf.to_jsonld(triples)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(text.rstrip("\n") + "\n")
        else:
            print(text)
    except (OSError, ValueError) as e:
        sys.exit(f"cairn-map: {e}")

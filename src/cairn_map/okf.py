"""Write cairn-map output as an Open Knowledge Format (OKF v0.2) bundle.

    /index.md          bundle root, okf_version
    /log.md            directory update log
    /semantic-map.md   every connection with its scores, roles and per-group signs
    /concepts/<slug>.md  one concept per term, linked to its neighbors

Frontmatter values are written as JSON, which is valid YAML flow syntax, so no YAML
library is needed. Everything is `status: draft` with no `verified` field: a person
reviews and verifies it before it counts as anything more than a computation.
"""

import json
import re
from collections import Counter
from pathlib import Path

from .metrics import ROLES
from .readers import fingerprint_term

ROLE_TEXT = {
    "contested_across_groups": "contested across groups",
    "contested_by_bundling": "contested only because bundling merged different terms",
    "bedrock_consensus": "bedrock consensus",
    "epistemic_bridge": "a bridge between otherwise separate areas",
    "catalytic_link": "a catalytic link through a less-recalled term",
    "local_anchor": "a local anchor inside a tight cluster",
    "peripheral_link": "no distinctive pattern",
}
TIER_TEXT = {
    "widely_recalled": "widely recalled in free-lists",
    "established_practice": "moderately recalled in free-lists",
    "emergent_or_niche": "rarely recalled in free-lists",
    "dialogically_surfaced": "present in the groups' maps but in no free-list (surfaced in dialogue)",
}
SIGN_TEXT = {"+": "+", "-": "−", "±": "±", None: "unsigned"}
BOUNDARY = (
    "Roles and scores come from which hexagons the groups placed side by side and from free-list "
    "recall. They say nothing about what the term means to the people who placed it. Adjacency in a "
    "facilitation artifact is not proof of a semantic or causal relationship."
)
SEMANTICFORGE = "Haina, X. (2026). *SemanticForge* [Computer software]. GitHub. https://github.com/xiaojialove-DRP/SemanticForge"


def _y(value):
    return json.dumps(value, ensure_ascii=False)


def _frontmatter(fields):
    lines = ["---"]
    for key, value in fields.items():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            lines.append(f"{key}:")
            lines += [f"  - {_y(item)}" for item in value]
        else:
            lines.append(f"{key}: {_y(value)}")
    return "\n".join(lines + ["---", ""])


def _slugs(terms):
    slugs, used = {}, Counter()
    for term in terms:
        base = re.sub(r"\W+", "-", term).strip("-") or "term"
        used[base] += 1
        slugs[term] = base if used[base] == 1 else f"{base}-{used[base]}"
    return slugs


def _display_names(doc):
    """Most common spelling contributors actually wrote for each term (terms are matched lowercased)."""
    spellings = {}
    for group in doc["groups"]:
        for edge in group["edges"]:
            for raw in edge["drawn_as"]:
                for written in (raw["from"], raw["to"]):
                    canon = fingerprint_term(written)
                    if canon in (edge["from"], edge["to"]):
                        spellings.setdefault(canon, Counter())[written] += 1
    return {t: c.most_common(1)[0][0] for t, c in spellings.items()}


def _signs(group_signs):
    return ", ".join(f"{g} {SIGN_TEXT[s]}" for g, s in group_signs.items())


def _as_written(node, n_lists, variants, merge_sources):
    """Bullets on how a term was actually written, and who merged other wordings into it."""
    groups_by_spelling = {}
    for g, spellings in node["written_as"]["hexagons"].items():
        for w in spellings:
            groups_by_spelling.setdefault(w, []).append(g)
    lines = ["* On hexagons: " + "; ".join(
        f"“{w}” ({'group' if len(gs) == 1 else 'groups'} {', '.join(gs)})"
        for w, gs in sorted(groups_by_spelling.items())) + "."]
    in_lists = node["written_as"]["free_lists"]
    if in_lists:
        written = ", ".join(f"“{w}”" + (f" in {k}" if len(in_lists) > 1 else "") for w, k in in_lists.items())
        lines.append(f"* In free-lists: named in {node['n_lists']} of {n_lists} lists, written {written}.")
    else:
        lines.append(f"* In free-lists: in none of the {n_lists} lists.")
    for v in variants.get(node["term"], []):
        who = "the groups' Apiary bundles" if merge_sources.get(v) == "apiary_bundles" else "the researcher's crosswalk"
        lines.append(f"* “{v}” was merged into this term by {who}.")
    return lines


def write_okf(out_dir, doc):
    out = Path(out_dir)
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"{out_dir}: directory is not empty; give a new or empty one")
    (out / "concepts").mkdir(parents=True, exist_ok=True)

    run, links = doc["run"], doc["links"]
    n_groups, n_lists = run["n_groups"], run["n_lists"]
    nodes = {n["term"]: n for n in doc["nodes"]}
    slug = _slugs(nodes)
    name = {t: t for t in nodes} | _display_names(doc)

    def ref(term):  # absences can be free-list-only terms, which have no concept doc
        return f"[{name[term]}](/concepts/{slug[term]}.md)" if term in slug else term

    def score(link):
        return round(link["n_groups"] / n_groups, 3)

    def order(link):
        return ROLES.index(link["role"]), -link["n_groups"], link["source"], link["target"]

    generated = {"by": f"cairn-map/{run['version']}", "at": run["run_at"]}
    inputs = [{"id": k, "resource": Path(v["path"]).name, "title": f"{k} input", "sha256": v["sha256"]}
              for k, v in run["inputs"].items()]
    cite = "".join(f"[^{s['id']}]" for s in inputs)
    map_description = (f"Consolidated adjacency map of {run['n_terms']} terms drawn by {n_groups} groups, "
                       f"with free-list salience from {n_lists} lists.")

    # --- semantic-map.md -------------------------------------------------------
    connections = []
    for link in sorted(links, key=order):
        c = {"source": f"/concepts/{slug[link['source']]}.md", "target": f"/concepts/{slug[link['target']]}.md",
             "connection_score": score(link), "basis": "shared-hexagon-edge"}
        c |= {k: link[k] for k in ("role", "sign", "group_signs", "n_groups", "flow_pct", "overlap_pct",
                                   "flow_z", "overlap_z") }
        if "review_bundles" in link:
            c["review_bundles"] = link["review_bundles"]
        connections.append(c)

    projection = run["projection"]
    left_out = [f"* `{k}`: {_y(v)}" for k, v in projection.items()
                if k not in ("statement", "consensus_weight") and v not in (0, [], {}, "")
                and not (isinstance(v, dict) and not any(v.values()))]
    body = [
        "# Purpose", "",
        f"This map consolidates {n_groups} groups' hexagonal maps into one graph of {run['n_terms']} terms "
        f"and {run['n_edges']} connections. Scores and roles were computed by cairn-map {run['version']}, "
        f"not assigned by hand.{cite}", "",
        "# Concepts", "",
        "| Concept | Tier | `salience_score` |", "|---|---|---:|",
        *[f"| {ref(t)} | {n['tier']} | {'—' if n['smith_s'] is None else n['smith_s']} |"
          for t, n in sorted(nodes.items(), key=lambda kv: (-(kv[1]['smith_s'] or 0), kv[0]))],
        "",
        "# Connections", "",
        "The `connections` frontmatter block is the full registry; this table makes it readable.", "",
        "| Concept A | Concept B | Role | Signs by group | `connection_score` |", "|---|---|---|---|---:|",
        *[f"| {ref(l['source'])} | {ref(l['target'])} | {l['role']} | {_signs(l['group_signs'])} | {score(l)} |"
          for l in sorted(links, key=order)],
        "",
        "# What this map leaves out", "",
        projection["statement"] + " In this bundle, `group_signs` on each connection stands in for the "
        "per-group maps, which are in cairn-map's JSON output.", "",
        *left_out, "",
        "# Score interpretation", "",
        "- `salience_score` is Smith's S: how often and how early a term was named across free-lists. "
        "Terms that appear only in the maps have no score; they surfaced in dialogue, not recall.",
        "- `connection_score` is the share of groups that placed the two terms on adjacent hexagons.",
        "- `role` combines that agreement with the connection's position in the consolidated graph "
        "(flow and neighborhood overlap) and its endpoints' salience. Roles are relative to this map.",
        "- `flow_z` and `overlap_z` compare each connection with maps whose labels were shuffled within "
        "each group's own layout. Values near 0 mean the pattern is what the layout alone would produce.",
        "",
        "# Knowledge stewardship", "",
        "- Every concept here is a computed draft. Treat it as a prompt for review by the groups, not a finding.",
        "- Keep disagreement visible: a contested connection should stay contested until the groups resolve it.",
        "- Record who reviews or changes these documents with a `verified` entry.",
        "",
        *[f"[^{s['id']}]: {s['title']} ({s['resource']})" for s in inputs],
    ]
    (out / "semantic-map.md").write_text(_frontmatter({
        "type": "Semantic Map",
        "title": "Semantic map",
        "description": map_description,
        "tags": ["semantic-map", "cairn-map"],
        "status": "draft",
        "generated": generated,
        "sources": inputs,
        "score_model": {
            "salience_score": {"applies_to": "concept", "range": [0, 1],
                               "interpretation": "Smith's S from free-lists; null when the term is in no free-list."},
            "connection_score": {"applies_to": "connection", "range": [0, 1],
                                 "interpretation": "Share of groups that placed the two terms on adjacent hexagons."},
        },
        "score_status": "computed",
        "score_method": "cairn-map",
        "params": run["params"],
        "projection": projection,
        "connections": connections,
    }) + "\n" + "\n".join(body) + "\n", encoding="utf-8")

    # --- concepts/<slug>.md ------------------------------------------------------
    map_source = [{"id": "semantic-map", "resource": "/semantic-map.md", "title": "Semantic map"}]
    variants = projection["merged_variants"] if isinstance(projection["merged_variants"], dict) else {}
    descriptions = {}
    for term, node in nodes.items():
        title = name[term]
        descriptions[term] = f"“{title}” in the consolidated semantic map: {TIER_TEXT[node['tier']]}."
        mine = sorted((l for l in links if term in (l["source"], l["target"])), key=order)
        lines = ["# Shared understanding", "",
                 f"_Not yet written. This section is for the groups' own account of what “{title}” means to them, "
                 "with examples, and of where they see it differently._", "",
                 # "Fencing" and "Validating" are borrowed from SemanticForge's five-layer framework
                 # (SEMANTICFORGE), asked of the groups rather than generated.
                 "## Fencing", "",
                 f"_When does “{title}” apply, and when doesn't it? Include any uses the groups don't want it "
                 "put to._", "",
                 "## Validating", "",
                 f"_If the groups agree to an AI system using “{title}”, how would they recognize that it uses it "
                 "the way they mean? For example: a question to ask it, an answer that fits, and one that misses. "
                 "These are tests of an AI system, not of this document; who confirmed this document goes in "
                 "the `verified` frontmatter._", "",
                 "# As written", "",
                 *_as_written(node, n_lists, variants, projection["merge_sources"]), "",
                 "# Connections", "",
                 "Terms the groups placed on adjacent hexagons, and how the merged map classifies each "
                 "connection.[^semantic-map]", ""]
        for l in mine:
            other = l["target"] if l["source"] == term else l["source"]
            line = (f"* {ref(other)} - {ROLE_TEXT[l['role']]}; placed adjacent by {l['n_groups']} of {n_groups} "
                    f"groups ({_signs(l['group_signs'])}).")
            if "review_bundles" in l:
                line += f" Review bundle(s): {', '.join(l['review_bundles'])}."
            lines.append(line)
        if node["absences"]:
            lines += ["", "# Absences", "",
                      f"Widely recalled terms that no group placed next to {title}: "
                      + ", ".join(ref(t) for t in node["absences"]) + "."]
        lines += ["", "# Interpretation boundary", "", BOUNDARY, "",
                  "[^semantic-map]: Semantic map computed by cairn-map."]
        (out / "concepts" / f"{slug[term]}.md").write_text(_frontmatter({
            "type": "Community Insight",
            "title": title,
            "description": descriptions[term],
            "tags": ["cairn-map", node["tier"]],
            "status": "draft",
            "generated": generated,
            "sources": map_source,
            "tier": node["tier"],
            "salience_score": {"value": node["smith_s"], "method": "smith-s",
                               "status": "computed" if node["smith_s"] is not None else "not-in-free-lists"},
            "shared_understanding": {"status": "not-written", "authored_by": None},
        }) + "\n" + "\n".join(lines) + "\n", encoding="utf-8")

    # --- index.md, log.md ------------------------------------------------------------
    (out / "index.md").write_text("\n".join([
        _frontmatter({"okf_version": "0.2"}),
        "# Semantic map bundle", "",
        f"Generated by cairn-map {run['version']}. Every document is a draft for review by the groups "
        "whose maps it draws on.", "",
        "## Map", "",
        f"* [Semantic map](semantic-map.md) - {map_description}", "",
        "## Concepts", "",
        *[f"* [{name[t]}](concepts/{slug[t]}.md) - {descriptions[t]}" for t in sorted(nodes)],
        "",
        "## Reviewing and editing", "",
        "This bundle is meant to be edited by hand. cairn-map never changes it, and a later cairn-map run "
        "writes a new bundle without these edits.", "",
        "1. Write the groups' account of a concept under **Shared understanding**, in their words where "
        "possible. Then set that concept's `shared_understanding` frontmatter to "
        '`{"status": "written", "authored_by": "..."}`, saying whose words they are: the groups\', a '
        "facilitator's summary, or an AI draft for the groups to revise.",
        "2. Leave the computed fields (`tier`, `salience_score`, and everything in `semantic-map.md`) as "
        "they are. They describe this run's inputs.",
        "3. Record who reviewed a document with a `verified` entry, and log each change in `log.md` under "
        "a dated heading. `verified` confirms the document itself. It is separate from a concept's "
        "**Validating** subsection, which holds the groups' tests for an AI system that uses the concept.",
        "",
        "## Credits", "",
        "The **Fencing** and **Validating** prompts in each concept are adapted from the five-layer framework "
        f"of SemanticForge: {SEMANTICFORGE}",
    ]) + "\n", encoding="utf-8")
    (out / "log.md").write_text("\n".join([
        "# Directory Update Log", "",
        f"## {run['run_at'][:10]}", "",
        f"* **Creation**: Generated by cairn-map {run['version']} from "
        f"{', '.join(s['resource'] for s in inputs)} (seed {run['params']['seed']}, "
        f"{run['params']['iterations']} null-model iterations).",
    ]) + "\n", encoding="utf-8")

"""RDF export of cairn-map output, as Turtle or JSON-LD (both from one list of triples).

Vocabularies reused: SKOS for terms and plain term-to-term links (skos:related), PROV-O for
how the map was made and from what, DCTerms for titles. A small cairn-map vocabulary (cm:)
covers what those don't: scores, tiers, roles and per-group signs.

A connection carries properties (role, scores, which groups drew it with what sign), so each
one is its own resource with two cm:endpoint values (the W3C n-ary relation pattern).
"""

import json
from collections import namedtuple
from urllib.parse import quote

from .okf import _display_names, _slugs

# ponytail: placeholder namespace; register it at w3id.org (or change it) before publishing data.
# Terms are defined in vocab/cairn-map.ttl; tests/test_rdf.py fails if the two drift apart.
CM = "https://w3id.org/cairn-map/vocab#"
PREFIXES = {
    "cm": CM,
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "prov": "http://www.w3.org/ns/prov#",
    "dcterms": "http://purl.org/dc/terms/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
}
DEFAULT_BASE = "https://example.org/cairn-map/"


class IRI(str):
    pass


Typed = namedtuple("Typed", "value datatype")  # lexical form + datatype IRI


def _iri(curie):
    prefix, local = curie.split(":", 1)
    return IRI(PREFIXES[prefix] + local)


RDF_TYPE, RDF_JSON = _iri("rdf:type"), _iri("rdf:JSON")
XSD_DOUBLE, XSD_DATETIME = _iri("xsd:double"), _iri("xsd:dateTime")


def _canonical_json(value):
    # the form JSON-LD gives rdf:JSON literals, so Turtle and JSON-LD carry identical values
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _camel(snake):
    return "".join(w.capitalize() for w in snake.split("_"))


def triples(doc, base=DEFAULT_BASE):
    base = base if base.endswith(("/", "#")) else base + "/"
    run, links, nodes = doc["run"], doc["links"], {n["term"]: n for n in doc["nodes"]}
    n_groups = run["n_groups"]
    absent_only = sorted({t for n in nodes.values() for t in n["absences"]} - set(nodes))
    slug = _slugs([*nodes, *absent_only])
    name = {t: t for t in slug} | _display_names(doc)
    variants = run["projection"]["merged_variants"]
    variants = variants if isinstance(variants, dict) else {}

    out = []

    def add(s, p, o):
        if o is not None:
            out.append((s, _iri(p), o))

    concept = lambda t: IRI(f"{base}concept/{slug[t]}")
    group = lambda g: IRI(f"{base}group/{quote(g, safe='')}")
    cm = lambda local: IRI(CM + local)
    sign = lambda s: s or "unlabeled"
    smap, act, agent = IRI(base + "map"), IRI(base + "run"), IRI(base + "agent/cairn-map")

    add(smap, "rdf:type", _iri("skos:ConceptScheme"))
    add(smap, "rdf:type", _iri("prov:Entity"))
    add(smap, "dcterms:title", "Semantic map")
    add(smap, "dcterms:description",
        f"Consolidated adjacency map of {run['n_terms']} terms drawn by {n_groups} groups, "
        f"with free-list salience from {run['n_lists']} lists.")
    add(smap, "dcterms:created", Typed(run["run_at"], XSD_DATETIME))
    add(smap, "prov:wasGeneratedBy", act)

    add(act, "rdf:type", _iri("prov:Activity"))
    add(act, "prov:endedAtTime", Typed(run["run_at"], XSD_DATETIME))
    add(act, "prov:wasAssociatedWith", agent)
    add(act, "cm:parameters", Typed(_canonical_json(run["params"]), RDF_JSON))
    add(act, "cm:projection", Typed(_canonical_json(run["projection"]), RDF_JSON))
    add(agent, "rdf:type", _iri("prov:SoftwareAgent"))
    add(agent, "rdfs:label", f"cairn-map {run['version']}")
    for key, info in run["inputs"].items():
        entity = IRI(f"{base}input/{key}")
        add(act, "prov:used", entity)
        add(entity, "rdf:type", _iri("prov:Entity"))
        add(entity, "dcterms:title", info["path"].replace("\\", "/").rsplit("/", 1)[-1])
        add(entity, "cm:sha256", info["sha256"])

    for g in sorted({g for link in links for g in link["groups"]}):
        add(group(g), "rdf:type", _iri("prov:Agent"))
        add(group(g), "rdf:type", cm("Group"))
        add(group(g), "rdfs:label", g)

    for term in [*sorted(nodes), *absent_only]:
        c = concept(term)
        add(c, "rdf:type", _iri("skos:Concept"))
        add(c, "skos:inScheme", smap)
        add(c, "skos:prefLabel", name[term])
        for v in variants.get(term, []):
            add(c, "skos:altLabel", v)
        node = nodes.get(term)
        if node is None:  # free-list-only term, here because it is some node's absence
            add(c, "cm:tier", cm("WidelyRecalled"))
            continue
        add(c, "cm:tier", cm(_camel(node["tier"])))
        add(c, "cm:salienceScore", node["smith_s"])
        for t in node["absences"]:
            add(c, "cm:absentNeighbor", concept(t))

    for link in links:
        a, b = link["source"], link["target"]
        conn = IRI(f"{base}connection/{slug[a]}--{slug[b]}")
        add(concept(a), "skos:related", concept(b))
        add(concept(b), "skos:related", concept(a))
        add(conn, "rdf:type", cm("Connection"))
        add(conn, "cm:endpoint", concept(a))
        add(conn, "cm:endpoint", concept(b))
        add(conn, "cm:role", cm(_camel(link["role"])))
        add(conn, "cm:sign", sign(link["sign"]))
        add(conn, "cm:connectionScore", round(link["n_groups"] / n_groups, 3))
        add(conn, "cm:groupCount", link["n_groups"])
        add(conn, "cm:flowPercentile", link["flow_pct"])
        add(conn, "cm:overlapPercentile", link["overlap_pct"])
        add(conn, "cm:flowZ", link["flow_z"])
        add(conn, "cm:overlapZ", link["overlap_z"])
        add(conn, "cm:basis", "shared-hexagon-edge")
        add(conn, "prov:wasGeneratedBy", act)
        for t in link.get("review_bundles", []):
            if t in slug:
                add(conn, "cm:reviewBundle", concept(t))
        for g, s in link["group_signs"].items():
            gs = IRI(f"{conn}/group/{quote(g, safe='')}")
            add(conn, "cm:drawnBy", group(g))
            add(conn, "cm:groupSign", gs)
            add(gs, "rdf:type", cm("GroupSign"))
            add(gs, "cm:group", group(g))
            add(gs, "cm:sign", sign(s))
    return out


# --- serializers -----------------------------------------------------------------

def _curie(iri):
    for prefix, ns in PREFIXES.items():
        local = iri[len(ns):]
        if iri.startswith(ns) and local.replace("_", "").isalnum():
            return f"{prefix}:{local}"
    return None


def _by_subject(trs):
    grouped = {}
    for s, p, o in trs:
        grouped.setdefault(s, {}).setdefault(p, []).append(o)
    return grouped


def _ttl_string(s):
    return '"' + (s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
                  .replace("\r", "\\r").replace("\t", "\\t")) + '"'


def _ttl(o):
    if isinstance(o, IRI):
        return _curie(o) or f"<{o}>"
    if isinstance(o, Typed):
        return f"{_ttl_string(o.value)}^^{_curie(o.datatype)}"
    if isinstance(o, bool):
        return "true" if o else "false"
    if isinstance(o, int):
        return str(o)
    if isinstance(o, float):
        return f"{_ttl_string(repr(o))}^^xsd:double"
    return _ttl_string(o)


def to_turtle(trs):
    out = [f"@prefix {p}: <{ns}> ." for p, ns in PREFIXES.items()] + [""]
    for s, preds in _by_subject(trs).items():
        parts = [f"    {'a' if p == RDF_TYPE else _ttl(p)} {', '.join(_ttl(o) for o in os)}"
                 for p, os in preds.items()]
        out.append(f"<{s}>\n" + " ;\n".join(parts) + " .\n")
    return "\n".join(out)


def _jsonld(o):
    if isinstance(o, IRI):
        return {"@id": _curie(o) or o}
    if isinstance(o, Typed):
        if o.datatype == RDF_JSON:
            return {"@value": json.loads(o.value), "@type": "@json"}
        return {"@value": o.value, "@type": _curie(o.datatype)}
    if isinstance(o, float):  # a bare JSON 1.0 would be read back as an integer
        return {"@value": o, "@type": "xsd:double"}
    return o


def to_jsonld(trs):
    graph = []
    for s, preds in _by_subject(trs).items():
        node = {"@id": s}
        for p, os in preds.items():
            if p == RDF_TYPE:
                node["@type"] = [_curie(o) or o for o in os]
            else:
                values = [_jsonld(o) for o in os]
                node[_curie(p)] = values[0] if len(values) == 1 else values
        graph.append(node)
    return json.dumps({"@context": {"@version": 1.1, **PREFIXES}, "@graph": graph}, indent=2, ensure_ascii=False)

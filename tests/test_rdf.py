import rdflib
from rdflib import Literal, URIRef
from rdflib.namespace import RDF, SKOS

from cairn_map import metrics, okf, rdf

CM = rdflib.Namespace(rdf.CM)
BASE = "https://example.org/test/"


def _doc():
    edges = [("A", "trust", "care", 1), ("B", "care", "trust", -1), ("B", "trust", "money", -1),
             ("C", "trust", "Caring", 1), ("C", "money", "power", 0), ("A", "care", "kin", 1)]
    lists = {"p1": [(1, "trust"), (2, "care"), (3, "family")], "p2": [(1, "trust"), (2, "power")]}
    result = metrics.run(edges, {"caring": "care"}, lists, n_iter=20)
    run = {"version": "test", "run_at": "2026-12-05T00:00:00+00:00", "params": {"seed": 0},
           "inputs": {"edges": {"path": "/somewhere/edges.csv", "sha256": "abc"}},
           **result["stats"], "projection": result["projection"]}
    return {"run": run, **result}


def _norm(graph):  # compare literal values, not lexical forms ("1.0" vs "1.0E0")
    return {(s, p, Literal(o.toPython()) if isinstance(o, Literal) and o.datatype != RDF.JSON else o)
            for s, p, o in graph}


def test_turtle_and_jsonld_are_the_same_graph():
    triples = rdf.triples(_doc(), BASE)
    ttl = rdflib.Graph().parse(data=rdf.to_turtle(triples), format="turtle")
    jld = rdflib.Graph().parse(data=rdf.to_jsonld(triples), format="json-ld")
    assert len(ttl) == len(triples)
    assert _norm(ttl) == _norm(jld)


def test_graph_content():
    g = rdflib.Graph().parse(data=rdf.to_turtle(rdf.triples(_doc(), BASE)), format="turtle")
    trust, care = URIRef(BASE + "concept/trust"), URIRef(BASE + "concept/care")
    assert (trust, RDF.type, SKOS.Concept) in g
    assert (trust, SKOS.related, care) in g and (care, SKOS.related, trust) in g
    assert (care, SKOS.altLabel, Literal("caring")) in g
    conn = URIRef(BASE + "connection/care--trust")
    assert (conn, CM.role, CM.ContestedAcrossGroups) in g
    assert {str(o) for o in g.objects(conn, CM.drawnBy)} == {BASE + "group/A", BASE + "group/B", BASE + "group/C"}
    # free-list-only terms that are someone's absence still get a concept, so the link resolves
    assert (URIRef(BASE + "concept/power"), RDF.type, SKOS.Concept) in g
    rows = g.query("""
        PREFIX cm: <%s> PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
        SELECT ?a ?b WHERE { ?c cm:role cm:ContestedAcrossGroups ; cm:endpoint ?x, ?y .
                             ?x skos:prefLabel ?a . ?y skos:prefLabel ?b . FILTER(STR(?a) < STR(?b)) }""" % rdf.CM)
    assert [(str(a), str(b)) for a, b in rows] == [("care", "trust")]


VOCAB = rdflib.Graph().parse(__file__.rsplit("/tests/", 1)[0] + "/vocab/cairn-map.ttl", format="turtle")
RDFS_LABEL = rdflib.RDFS.label


def test_vocabulary_defines_every_cm_term_the_export_uses():
    g = rdflib.Graph().parse(data=rdf.to_turtle(rdf.triples(_doc(), BASE)), format="turtle")
    used = {t for triple in g for t in triple if isinstance(t, URIRef) and str(t).startswith(rdf.CM)}
    undefined = {str(t) for t in used if (t, RDFS_LABEL, None) not in VOCAB}
    assert not undefined


def test_vocabulary_roles_and_tiers_match_the_code():
    precedence = {str(r): int(p) for r, p in VOCAB.subject_objects(CM.precedence)}
    assert precedence == {rdf.CM + rdf._camel(r): i for i, r in enumerate(metrics.ROLES, start=1)}
    tiers = {str(t) for t in VOCAB.subjects(RDF.type, CM.Tier)}
    assert tiers == {rdf.CM + rdf._camel(t) for t in okf.TIER_TEXT}

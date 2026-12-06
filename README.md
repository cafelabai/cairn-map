<p align="center">
  <img src="docs/logo.png" alt="cairn-map logo: a cairn of six flat grey stones, the third from the top purple" width="160">
</p>

# cairn-map

[![License: MIT](https://img.shields.io/github/license/cafelabai/cairn-map)](LICENSE)

Reads hexagonal knowledge maps drawn by several groups plus free-lists from
participants, and writes each term's salience tier and each link's role (consensus,
bridge, contested, …), with null-model z-scores, as JSON, an Open Knowledge Format
bundle, or RDF.

## Run

```bash
uv run cairn-map --edges edges.csv --freelists lists.csv -o roles.json
uv run cairn-map --hive project.hive.json --freelists lists.csv -o roles.json
uv run cairn-map --edges edges.csv --freelists lists.csv -f okf -o bundle/      # Open Knowledge Format
uv run cairn-map --edges edges.csv --freelists lists.csv -f turtle -o map.ttl    # RDF (or -f jsonld)
```

To try it, run the synthetic worked example in [`examples/`](examples/), which also explains what to look for in the output.

Options: `-f/--format json|okf|turtle|jsonld` (json), `--base-iri` (RDF only), `--crosswalk`, `--iterations` (1000), `--seed` (0), `--flow-sign magnitude|positive_only`,
`--high` / `--low` percentile thresholds (75 / 25), `--max-neighbors` (8).

## Inputs

| File | Columns | Notes |
|---|---|---|
| edges | `group_id, from, to[, sign]` | One row per tile adjacency. `sign`: `+`/`-`/`1`/`-1`; blank = unlabeled. Undirected. |
| crosswalk (optional) | `term, canonical` | Merges variants. Blank `canonical` drops the term. Works with either source; with a hive export, [Apiary](https://github.com/CEnTRInnovations/apiary)'s bundle decisions win and the crosswalk fills in the rest, typically free-list wordings. |
| free-lists | `participant_id, rank, item` | Rank 1 = first recalled. |
| hive export | [Apiary Hive](https://github.com/CEnTRInnovations/apiary-hive) `apiary-hive-provenance` JSON | Replaces the edges file: uses `raw_edges` and bundle decisions. |

All terms are matched case- and whitespace-insensitively (NFKC, lowercased). The projection's
`merge_sources` records whether each merge or drop came from Apiary's bundles (the group process)
or from the crosswalk (the researcher), and `crosswalk_overridden` lists entries Apiary overruled.

## Output

```text
run          inputs (sha256), params, counts
  projection what merging the groups' maps dropped or changed: direction, ignored weights,
             merged variants, dropped terms and edges, collapsed free-list items, hidden neighbors
nodes        per term: tier, Smith's S, how it was written, ranked neighbors (role, sign, votes, groups, flow, overlap, z), absences
links        every consolidated link (uncapped), same fields, with per-group signs
groups       each group's map as drawn: canonical edges, each with the raw edges it came from
```

Every field in every format is specified in [`docs/output-spec.md`](docs/output-spec.md).

Every neighbor lists the `groups` that drew it, so any consolidated link can be traced back to
the maps in `groups`. Roles describe the merged graph only; within a single map, structure is
fixed by tile layout, so no per-group flow or overlap is reported.

## Knowledge graph exports

### `-f okf -o DIR`

Writes an [Open Knowledge Format](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md)
v0.2 bundle: `index.md`, `log.md`, `semantic-map.md` (every connection with `connection_score`, role and
per-group signs in its frontmatter), and one `concepts/<term>.md` per term with `salience_score` (Smith's S)
how the term was written, and links to its neighbors. Each concept opens with an empty **Shared
understanding** section: cairn-map never writes meaning, so that is left for the groups, and `index.md`
explains how to edit the bundle by hand. Every document is `status: draft` with no `verified` entry, so
it stays a computed draft until someone reviews it. The directory must be new or empty.

- `salience_score`: Smith's S; null for terms found only in the maps.
- `connection_score`: share of groups that placed the two terms on adjacent hexagons.

### `-f turtle` / `-f jsonld`

The same graph as RDF, in either serialization. Reuses SKOS (`skos:Concept`, `skos:prefLabel`,
`skos:altLabel` for merged variants, `skos:related` between adjacent terms), PROV-O (the run, its
inputs with sha256, the groups as agents) and DCTerms. A small `cm:` vocabulary covers the rest:
each connection is a `cm:Connection` with two `cm:endpoint`s, a `cm:role`, `cm:connectionScore`,
z-scores, and one `cm:GroupSign` per group that drew it. Parameters and the projection block are
`rdf:JSON` literals on the run. Set `--base-iri` to a namespace you control; the default is a placeholder.

The `cm:` terms are defined in [`vocab/cairn-map.ttl`](vocab/cairn-map.ttl): labels, definitions,
domains and ranges, role precedence. It is deliberately light OWL, with no class axioms, because roles
and tiers are relative per-run measurements rather than facts to reason from. Its namespace
(`https://w3id.org/cairn-map/vocab#`) is a placeholder until registered.

```sparql
SELECT ?a ?b WHERE { ?c cm:role cm:ContestedAcrossGroups ; cm:endpoint ?x, ?y .
                     ?x skos:prefLabel ?a . ?y skos:prefLabel ?b . FILTER(STR(?a) < STR(?b)) }
```

## Method

1. **Consolidate** groups' maps into one undirected graph; consensus weight = number of groups drawing a pair.
2. **Smith's S** per free-list item. Terms only in maps are `dialogically_surfaced`.
3. **Edge flow**: current-flow betweenness, per connected component. **Neighborhood overlap**
   (Onnela et al. 2007): |N(i)∩N(j)| / (|N(i)∪N(j)| − 2).
4. **Null model**: permute term labels within each group's own map, re-consolidate, recompute;
   z-scores per pair. Within one map, layout fixes structure — meaning shows up only across groups.
5. **Roles**, first match wins: `contested_across_groups` / `contested_by_bundling`,
   `bedrock_consensus`, `epistemic_bridge`, `catalytic_link`, `local_anchor`, `peripheral_link`.

## Test

```bash
uv run pytest
```

## About

cairn-map is developed by the **[Community AI For Education (CAFE) Lab](https://cafelab.ai)** at Indiana University
Indianapolis (School of Education and Office of Research). It implements the **Model** step of
*Community-Engaged AI Design*, an approach in which communities help decide how their knowledge is
expressed, organized, modeled, governed and evaluated throughout AI development:

1. **Express**: partners author their insights (Insight Stones; Calo et al., 2020).
2. **Aggregate & relate**: groups arrange the insights on hexagonal maps in [Apiary](https://github.com/CEnTRInnovations/apiary), the sensemaking
   canvas, and [Apiary Hive](https://github.com/CEnTRInnovations/apiary-hive) aggregates the groups' exported `.bee` files.
3. **Model**: cairn-map consolidates the maps and free-lists into weighted concepts and connections.
4. **Register**: the results are recorded in Open Knowledge Format, with provenance, status and use boundaries.

Communities can revise, restrict or withdraw what they contributed at every step. Each step is a
transformation that involves interpretive choices, so cairn-map reports what consolidation changed
(the projection block), records which groups drew every connection, and marks every output as a
draft until people review it.

Contact: Jeremy F. Price, jfprice@iu.edu

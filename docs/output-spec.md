# cairn-map output specification

Describes the output of **cairn-map 0.1.0** as built. It records what the tool writes today,
field by field, in all four formats. It is not a promise about future versions: see
[Stability](#stability) and [Known limits](#known-limits).

Examples below come from the synthetic worked example in [`examples/`](../examples/).

## Contents

1. [Shared conventions](#shared-conventions)
2. [JSON (`-f json`)](#json--f-json)
3. [Open Knowledge Format bundle (`-f okf`)](#open-knowledge-format-bundle--f-okf)
4. [RDF (`-f turtle`, `-f jsonld`)](#rdf--f-turtle--f-jsonld)
5. [What each format carries](#what-each-format-carries)
6. [Computation reference](#computation-reference)
7. [Process behavior](#process-behavior)
8. [Stability](#stability)
9. [Known limits](#known-limits)

## Shared conventions

**Term identity.** Every term is reduced to a *fingerprint*: Unicode NFKC, lowercased, runs of
whitespace collapsed to one space, trimmed. This is the same rule [Apiary Hive](https://github.com/CEnTRInnovations/apiary-hive) uses. A crosswalk or an
[Apiary](https://github.com/CEnTRInnovations/apiary) bundle then maps fingerprints to a *canonical term*, or to nothing (the term is dropped). In
JSON, every `term`, `source`, `target`, `from` and `to` is a canonical fingerprint. Only
`groups[].edges[].drawn_as` keeps what participants actually wrote.

**Display names** (OKF and RDF only). A concept's title or `skos:prefLabel` is the spelling that
appears most often in the groups' raw edges. If no raw edge spells the term, the fingerprint is used.

**Undirected pairs.** A connection is an unordered pair, and the code-point-smaller term is always
`source` (or `from`).

**Signs.** Edge signs are `"+"`, `"-"`, `"±"` (both signs present), or `null` (unlabeled). The RDF
output writes the literal `"unlabeled"` instead of `null`.

**Draft status.** No format claims its content is reviewed. OKF documents carry `status: "draft"` and
no `verified` entry. JSON and RDF have no status field: treat them as computed drafts too.

**Determinism.** With the same inputs, parameters and dependency versions, every byte of output is
identical except the run timestamp (`run.run_at`; OKF `generated.at` and the `log.md` date; RDF
`dcterms:created` / `prov:endedAtTime`). The null model is seeded by `--seed`.

## JSON (`-f json`)

A single UTF-8 object, indented 2 spaces, with non-ASCII characters written as-is. It goes to `-o FILE`
or to stdout, always followed by a newline.

```text
{ run, nodes, links, groups }
```

### `run`

| Field | Type | Meaning |
|---|---|---|
| `tool` | string | Always `"cairn-map"`. |
| `version` | string | Installed package version, e.g. `"0.1.0"`. |
| `run_at` | string | UTC finish time, ISO 8601 to the second, e.g. `"2026-12-06T16:12:43+00:00"`. |
| `inputs` | object | One key per input given: `hive` or `edges`, `crosswalk` (optional), `freelists`. Each is `{path, sha256}`. `path` is exactly as typed on the command line. |
| `params` | object | `iterations`, `seed`, `flow_sign`, `high_pct`, `low_pct`, `max_neighbors`, as used. |
| `n_groups` | int | Groups with at least one edge left after canonicalization. |
| `n_lists` | int | Participants with at least one non-blank free-list item. |
| `n_terms` | int | Length of `nodes`. |
| `n_edges` | int | Length of `links`. |
| `projection` | object | What consolidation dropped or changed. See below. |

### `run.projection`

| Field | Type | Meaning |
|---|---|---|
| `statement` | string | Fixed sentence saying what the merge did. |
| `direction` | string | Always `"all edges treated as undirected"`. |
| `directed_groups` | string[] | Hive contributors marked directed, whose direction was discarded. Always `[]` for `--edges`. |
| `edge_weights_ignored` | int | Raw edges whose `weight` was anything but blank or 1. |
| `consensus_weight` | string | Always `"number of groups drawing the pair"`. |
| `merged_variants` | object **or** string | `{canonical: [raw fingerprints merged into it]}`. Older hive exports without `raw_edges` instead give the string `"applied before export; not recoverable"`. |
| `dropped_terms` | string[] | Raw fingerprints mapped to nothing (rejected bundle, or blank `canonical` in the crosswalk). |
| `merge_sources` | object | `{raw fingerprint: "apiary_bundles" \| "crosswalk"}` for every merged or dropped term: who decided it, the group process or the researcher. |
| `crosswalk_overridden` | object[] | `{term, bundle, crosswalk}`: crosswalk entries that Apiary's bundles overruled. |
| `edges_dropped` | object | `{rejected_term, self_loop_after_merge}`: raw edges lost, with the reason. |
| `edges_collapsed_within_group` | int | Raw edges that one group drew more than once for the same canonical pair, beyond the first. |
| `edges_excluded_from_flow` | int | With `--flow-sign positive_only`, links whose sign is not `"+"`. Otherwise `0`. |
| `freelist_items_dropped` | int | Free-list items whose term was dropped. |
| `freelist_items_collapsed` | int | Items that repeat a canonical term already earlier in the same list. |
| `hive_only_terms` | int | Nodes with no free-list mention (tier `dialogically_surfaced`). |
| `freelist_only_terms` | int | Free-list terms on no map. These have no node. |
| `neighbors_hidden_by_cap` | int | Neighbor entries left out of `nodes[].neighbors` by `--max-neighbors`, summed over all nodes. |
| `border_notes` | string | Always `"not in input"`. Reserved for Apiary border notes. |

Edge and free-list rows with a blank term are skipped when read and are not counted here.

### `nodes[]`

One entry per term that appears in at least one link, sorted by `term`.

| Field | Type | Meaning |
|---|---|---|
| `term` | string | Canonical fingerprint. |
| `tier` | string | `widely_recalled`, `established_practice`, `emergent_or_niche` or `dialogically_surfaced`. See [Tiers](#tiers). |
| `smith_s` | number \| null | Smith's S, rounded to 4 places. `null` for terms in no free-list. |
| `n_lists` | int | Free-lists that name the term in any wording. `0` for `dialogically_surfaced` terms. |
| `written_as` | object | How the term was actually written. `hexagons`: `{group_id: [spellings]}` from the edges that survived consolidation. `free_lists`: `{spelling: number of lists using it}`. Spellings are trimmed but otherwise as written; merged variants appear under the term they were merged into. |
| `neighbors` | object[] | At most `max_neighbors` [link entries](#link-entry) with `term` (the other end) instead of `source`/`target`. Sorted by role precedence, then flow (descending), then term. |
| `absences` | string[] | Widely recalled terms not linked to this one, sorted. May include free-list-only terms, which have no node. |

### `links[]`

Every consolidated connection, with no cap, sorted by (`source`, `target`). Each is
`{source, target}` plus a link entry.

### Link entry

| Field | Type | Meaning |
|---|---|---|
| `role` | string | One of seven roles. See [Roles](#roles). |
| `sign` | string \| null | Majority of group votes: `"+"`, `"-"`, `"±"` on a tie, `null` if no group labeled it. **A majority sign, even when `role` is contested**: read it together with `role` and `group_signs`. |
| `sign_votes` | object | `{"+", "-", "unlabeled"}`: how many groups voted each way. A group that drew both signs counts in both `+` and `-`, so the sum can exceed `n_groups`. |
| `n_groups` | int | Groups that drew this pair. |
| `groups` | string[] | Their group ids, sorted. Each can be traced in `groups[]`. |
| `group_signs` | object | `{group_id: sign}` for each group that drew it. A group's sign is `"±"` when merging left it with both signs. |
| `flow_pct` | int | Percentile rank (0–100) of this link's edge flow among all links. |
| `overlap_pct` | int | Same, for neighborhood overlap. |
| `flow_z` | number \| null | z-score against the null model, 2 places. `null` when the null distribution has no spread. |
| `overlap_z` | number \| null | Same, for overlap. |
| `notes` | array | Always `[]`. Reserved for border notes. |
| `review_bundles` | string[] | Present only on `contested_by_bundling`: the canonical terms whose merges produced the conflict. |

### `groups[]`

Each group's map as drawn, sorted by `group_id`.

| Field | Type | Meaning |
|---|---|---|
| `group_id` | string | From the `group_id` column or the hive `contributor_id`. |
| `n_edges` | int | Distinct canonical pairs this group drew. |
| `edges[]` | object[] | `{from, to, sign, drawn_as}`, sorted. `from`/`to` are canonical and `sign` is the group's sign. `drawn_as` lists the raw edges behind it in input order: `{from, to, sign}`, with terms as written (whitespace trimmed) and in the drawn direction. |

## Open Knowledge Format bundle (`-f okf`)

An [OKF v0.2](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md) bundle.
`-o DIR` is required, and the directory must be new or empty.

```text
DIR/
  index.md          okf_version "0.2"; links to the map and every concept; how to review and edit
  log.md            "# Directory Update Log": one Creation entry dated run_at
  semantic-map.md   full connection registry, projection, parameters
  concepts/<slug>.md  one per node
```

Frontmatter sits between `---` lines. Each value is a JSON literal, which is valid YAML flow syntax,
and lists of objects are written one item per line. Links inside the bundle are root-relative
(`/concepts/care.md`), except in `index.md`, which links relatively (`concepts/care.md`).

**Slugs.** Every run of non-word characters in a canonical term becomes `-`, trimmed at the ends; an
empty result becomes `term`. Collisions get `-2`, `-3`, … in sorted-term order.

### `semantic-map.md`

| Frontmatter | Value |
|---|---|
| `type` | `"Semantic Map"` |
| `title` | `"Semantic map"` |
| `description` | `"Consolidated adjacency map of N terms drawn by G groups, with free-list salience from L lists."` |
| `tags` | `["semantic-map", "cairn-map"]` |
| `status` | `"draft"` |
| `generated` | `{"by": "cairn-map/<version>", "at": run_at}` |
| `sources` | `[{id, resource, title, sha256}]`, one per input. `resource` is the file name only. |
| `score_model` | Range and meaning of `salience_score` and `connection_score`. |
| `score_status` / `score_method` | `"computed"` / `"cairn-map"` |
| `params` | As in JSON. |
| `projection` | As in JSON, in full. |
| `connections` | Every link, sorted by role precedence, then `n_groups` descending, then source and target. |

Each connection holds `source` and `target` (concept paths), `connection_score` (`n_groups / G`, 3
places), `basis: "shared-hexagon-edge"`, `role`, `sign`, `group_signs`, `n_groups`, `flow_pct`,
`overlap_pct`, `flow_z`, `overlap_z`, and `review_bundles` when present.

The body has these sections: Purpose, Concepts (table by `salience_score`), Connections (table),
What this map leaves out (every non-empty projection field), Score interpretation, and Knowledge
stewardship, followed by one footnote per input.

### `concepts/<slug>.md`

| Frontmatter | Value |
|---|---|
| `type` | `"Community Insight"` |
| `title` | Display name |
| `description` | `"“<title>” in the consolidated semantic map: <tier text>."` |
| `tags` | `["cairn-map", <tier>]` |
| `status` | `"draft"` |
| `generated` | As above. |
| `sources` | `[{"id": "semantic-map", "resource": "/semantic-map.md", ...}]` |
| `tier` | As in JSON. |
| `salience_score` | `{"value": smith_s, "method": "smith-s", "status": "computed" \| "not-in-free-lists"}` |
| `shared_understanding` | `{"status": "not-written", "authored_by": null}`. People who edit the bundle set it to `"written"` and say whose words they are. |

The body has these sections:

1. **Shared understanding**: an italic placeholder. cairn-map never writes meaning. This is where the
   groups' account goes when the bundle is edited (see `index.md`). It ends with two subsections,
   layers borrowed from [SemanticForge](https://github.com/xiaojialove-DRP/SemanticForge) (Haina, 2026; see
   [References](#references)), each one italic question:
   - **Fencing**: when the term applies, when it doesn't, and any uses the groups don't want it put to.
   - **Validating**: if the groups agree to AI use, how they would recognize an AI system using the
     term the way they mean it (a question to ask, a fitting answer, a missing one). These test an AI
     system, not the document. Who confirmed the document goes in the `verified` frontmatter, which
     cairn-map never writes.
2. **As written**: the spellings on hexagons and which groups used each one; in how many free-lists
   the term was named, and how it was written there; and, for each merged variant, whether the
   groups' Apiary bundles or the researcher's crosswalk merged it.
3. **Connections**: **every** link to this term, not capped, in semantic-map order.
4. **Absences**: only if there are any. Free-list-only terms are plain text because they have no
   concept document.
5. **Interpretation boundary**: a fixed paragraph saying that adjacency is not proof of a semantic or
   causal relationship. It is repeated in every concept so the caveat stays with the text when a
   single document is read or retrieved on its own.

## RDF (`-f turtle`, `-f jsonld`)

Turtle and JSON-LD hold the same triples. Each property is defined in
[`vocab/cairn-map.ttl`](../vocab/cairn-map.ttl), and `tests/test_rdf.py` fails if the code and the
vocabulary drift apart.

| Prefix | Namespace |
|---|---|
| `cm:` | `https://w3id.org/cairn-map/vocab#` (placeholder, not registered) |
| `skos:`, `prov:`, `dcterms:`, `rdf:`, `rdfs:`, `xsd:` | The standard W3C / DCMI namespaces |

### IRIs

`BASE` is `--base-iri`, default `https://example.org/cairn-map/`. A `/` is added if it does not end
in `/` or `#`.

| Resource | IRI | Types |
|---|---|---|
| The map | `BASE map` | `skos:ConceptScheme`, `prov:Entity` |
| The run | `BASE run` | `prov:Activity` |
| The tool | `BASE agent/cairn-map` | `prov:SoftwareAgent` |
| An input | `BASE input/<hive\|edges\|crosswalk\|freelists>` | `prov:Entity` |
| A group | `BASE group/<percent-encoded id>` | `prov:Agent`, `cm:Group` |
| A term | `BASE concept/<slug>` | `skos:Concept` |
| A connection | `BASE connection/<slug a>--<slug b>` | `cm:Connection` |
| One group's sign on it | `<connection>/group/<percent-encoded id>` | `cm:GroupSign` |

Slugs follow the OKF rule.

### Properties

| Subject | Properties |
|---|---|
| Map | `dcterms:title`, `dcterms:description`, `dcterms:created` (`xsd:dateTime`), `prov:wasGeneratedBy` → run |
| Run | `prov:endedAtTime`, `prov:wasAssociatedWith` → tool, `prov:used` → each input, `cm:parameters` and `cm:projection` (`rdf:JSON` literals: canonical JSON with sorted keys and no spaces) |
| Tool | `rdfs:label "cairn-map <version>"` |
| Input | `dcterms:title` (file name only), `cm:sha256` |
| Group | `rdfs:label` (the group id) |
| Term | `skos:inScheme` → map, `skos:prefLabel` (display name), `skos:altLabel` (each merged variant), `cm:tier`, `cm:salienceScore` (omitted when null), `cm:absentNeighbor` → term, `skos:related` → each linked term (both directions) |
| Connection | `cm:endpoint` ×2, `cm:role`, `cm:sign`, `cm:connectionScore`, `cm:groupCount`, `cm:flowPercentile`, `cm:overlapPercentile`, `cm:flowZ` / `cm:overlapZ` (omitted when null), `cm:basis "shared-hexagon-edge"`, `cm:reviewBundle` → term, `cm:drawnBy` → group, `cm:groupSign` → group sign, `prov:wasGeneratedBy` → run |
| Group sign | `cm:group` → group, `cm:sign` |

Roles and tiers are named individuals in CamelCase (`cm:ContestedAcrossGroups`, `cm:WidelyRecalled`,
…). Floats are typed `xsd:double`, integers are plain, and strings have no language tag.

A free-list-only term named in some node's absences is emitted as a `skos:Concept` too, with
`cm:tier cm:WidelyRecalled` and nothing else: no salience score and no connections.

**JSON-LD shape.** `{"@context": {"@version": 1.1, <prefixes>}, "@graph": [...]}`, with one node object
per subject. Properties are CURIEs. Single values are bare and multiple values are arrays. `rdf:JSON`
literals become `{"@value": <object>, "@type": "@json"}`.

## What each format carries

| Content | JSON | OKF | RDF |
|---|:-:|:-:|:-:|
| Run provenance: inputs with sha256, parameters, time | ✓ (full paths) | ✓ (file names) | ✓ (file names) |
| Projection | ✓ | ✓ | ✓ (one JSON literal) |
| Tiers, Smith's S, absences | ✓ | ✓ | ✓ |
| Every link with role, scores and per-group signs | ✓ | ✓ | ✓ |
| `sign_votes` | ✓ | — | — |
| Capped, ranked neighbor lists | ✓ | — | — |
| Each group's map as drawn (`groups`, `drawn_as`) | ✓ | — | — |
| Display names, merged variants as labels | — | ✓ (titles) | ✓ |
| How terms were written (per-group spellings, free-list wordings) | ✓ | ✓ | merged variants only (`skos:altLabel`) |
| Readable prose, interpretation boundary, `status: draft` | — | ✓ | — |
| A place for the groups' shared understanding | — | ✓ | — |

JSON is the complete record. OKF and RDF drop the per-group maps, so tracing a connection back to the
raw edges a group drew needs the JSON.

## Computation reference

### Smith's S

Smith (1993), as corrected by Smith and Borgatti (1997). For each free-list *i* of length *L* (non-blank items) and an item at rank *r*, the term earns
(*L* − *r* + 1) / *L*. *S* is the sum of those earnings divided by the number of lists. If one list
names a canonical term twice (after merging), only the better rank counts. *S* is in [0, 1] when ranks
run from 1 to *L*.

### Tiers

*P*high and *P*low are the `--high` / `--low` percentiles (NumPy's default linear interpolation) of *S*
over **every** free-list term, including terms on no map.

| Tier | Condition |
|---|---|
| `dialogically_surfaced` | Term is in no free-list |
| `widely_recalled` | *S* ≥ *P*high |
| `emergent_or_niche` | *S* ≤ *P*low |
| `established_practice` | Otherwise |

### Structure

The consolidated graph is undirected, with weight = `n_groups`.

- **Flow**: edge current-flow betweenness (Brandes & Fleischer, 2005; Newman, 2005; NetworkX, normalized, weighted), computed within each
  connected component. A component that is a single edge has flow 1.0. With `positive_only`, flow is
  computed on `"+"` links alone, and every other link has flow 0.
- **Overlap**: |N(a) ∩ N(b)| / (|N(a) ∪ N(b)| − 2) on the full graph, or 0 when the denominator is ≤ 0
  (Onnela et al., 2007).
- **Percentile rank**: round(100 × share of links with a value ≤ this one).

### Null model

For each of `--iterations` rounds, every group's term labels are shuffled among that group's own
terms (a permutation), so each group's layout is kept. The shuffled maps are re-consolidated, and flow
and overlap are recomputed. A pair missing from a shuffled round scores 0. Then
z = (observed − mean) / population SD, rounded to 2 places, or `null` if the SD is 0.

### Roles

High and low thresholds for flow and overlap are the `--high` / `--low` percentiles over all links.
The first matching rule wins, and this order is the role precedence.

| # | Role | Condition |
|---|---|---|
| 1 | `contested_across_groups` | Groups voted both + and −, and some raw (pre-merge) pair carries both signs |
| 2 | `contested_by_bundling` | Groups voted both + and −, but only because merging joined different raw pairs |
| 3 | `bedrock_consensus` | High overlap, high flow, and both ends `widely_recalled` |
| 4 | `epistemic_bridge` | Low overlap and high flow |
| 5 | `catalytic_link` | High flow, and either end `emergent_or_niche` or `dialogically_surfaced` |
| 6 | `local_anchor` | High overlap and low flow |
| 7 | `peripheral_link` | None of the above |

"High" means ≥ the high threshold, and "low" means ≤ the low threshold. On small maps one link can be
both.

### Absences

For each node: terms with *S* ≥ *P*high, minus the node itself and every term linked to it (over all
links, not just the capped neighbors), sorted.

## Process behavior

| Situation | Behavior |
|---|---|
| Success | Exit 0. JSON, Turtle and JSON-LD go to `-o FILE` or stdout. OKF goes to `-o DIR`. |
| Bad arguments, or `-f okf` without `-o` | Usage message on stderr, exit 2 |
| Unreadable input, missing column, non-integer rank, no free-lists, no edges left, OKF directory not empty | `cairn-map: <message>` on stderr, exit 1. Nothing is written. |
| Directed hive contributors, or a crosswalk entry Apiary overruled | `warning: …` on stderr, then the run continues and the case is recorded in `projection` |

## Stability

- The JSON has no schema version of its own. `run.version` (the package version) is the only signal
  that the shape may have changed.
- Concept and connection slugs, and the RDF IRIs built from them, are **per run**. A new term can take
  over a slug and push an existing term to `-2`. Don't use them as persistent identifiers across runs.
- Roles, tiers and percentiles are relative to one map and its thresholds. Comparing them across runs
  with different inputs doesn't compare like with like.

## Known limits

1. **`sign` is a majority vote.** A contested link still gets the majority sign, e.g. trust–care is
   `"+"` with A +, B +, C −. Consumers that show `sign` without `role` hide the disagreement.
2. **JSON records input paths as typed**, which can include local folder names. OKF and RDF keep only
   file names. Check `run.inputs[].path` before sharing JSON.
3. **No disclosure, consent or governance fields.** No format can mark a term, group or connection as
   restricted, or record who may see or reuse the output. The draft status and the OKF
   `shared_understanding` status are the only stewardship signals in the data.
4. **`merged_variants` has two types** (an object, or a string for older hive exports).
5. **Free-list ranks are not validated.** Ranks outside 1…*L* give *S* outside [0, 1].
6. **Reserved fields** (`notes`, `border_notes`) are always empty until Apiary exports border notes.
7. **Placeholder namespaces.** `cm:` and the default `--base-iri` must be replaced or registered
   before RDF is published.
8. **Small maps give unstable roles.** With *n* links, each link moves a percentile by about 100/*n*
   points (≈11 in the worked example).

## References

Brandes, U., & Fleischer, D. (2005). Centrality measures based on current flow. In *Proceedings of the 22nd Symposium on Theoretical Aspects of Computer Science (STACS 2005)* (Lecture Notes in Computer Science, Vol. 3404, pp. 533–544). Springer. https://doi.org/10.1007/978-3-540-31856-9_44

Haina, X. (2026). *SemanticForge* [Computer software]. GitHub. https://github.com/xiaojialove-DRP/SemanticForge

Newman, M. E. J. (2005). A measure of betweenness centrality based on random walks. *Social Networks*, *27*(1), 39–54. https://doi.org/10.1016/j.socnet.2004.11.009

Onnela, J.-P., Saramäki, J., Hyvönen, J., Szabó, G., Lazer, D., Kaski, K., Kertész, J., & Barabási, A.-L. (2007). Structure and tie strengths in mobile communication networks. *Proceedings of the National Academy of Sciences*, *104*(18), 7332–7336. https://doi.org/10.1073/pnas.0610245104

Smith, J. J. (1993). Using ANTHOPAC 3.5 and a spreadsheet to compute a free-list salience index. *Cultural Anthropology Methods*, *5*(3), 1–3. https://doi.org/10.1177/1525822X9300500301

Smith, J. J., & Borgatti, S. P. (1997). Salience counts—and so does accuracy: Correcting and updating a measure for free-list-item salience. *Journal of Linguistic Anthropology*, *7*(2), 208–209. https://doi.org/10.1525/jlin.1997.7.2.208

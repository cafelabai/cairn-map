# Worked example

Synthetic data: three groups (A, B, C), seven terms, four free-lists. No real participants.

| File | Contents |
|---|---|
| `edges.csv` | Each group's hive as adjacent pairs, with the sign the group gave each one |
| `crosswalk.csv` | One merge: group C wrote "Listening", which joins `listen` |
| `freelists.csv` | Four participants' lists, in the order they named terms |

## Run it

From the repository root:

```bash
uv run cairn-map --edges examples/edges.csv --crosswalk examples/crosswalk.csv --freelists examples/freelists.csv -o out.json
uv run cairn-map --edges examples/edges.csv --crosswalk examples/crosswalk.csv --freelists examples/freelists.csv -f okf -o bundle/
uv run cairn-map --edges examples/edges.csv --crosswalk examples/crosswalk.csv --freelists examples/freelists.csv -f turtle -o map.ttl
```

## What to look for

**Salience tiers.** trust and care are each named by three of the four people, mostly early, so both
have Smith's S = 0.67 and are `widely_recalled`. listen and kin appear on the hives but in no list:
`dialogically_surfaced`. family appears only in a list, so it has no node.

**Roles.**

| Connection | Role | Why |
|---|---|---|
| trust–care | `contested_across_groups` | A and B signed it +, C signed it − |
| trust–money | `epistemic_bridge` | The only route between the money–power corner and the rest (flow z ≈ 3.6) |
| kin–listen | `local_anchor` | Its ends share most of their neighbors, but little flow passes through it |
| care–listen | `peripheral_link` | See below |

**A result worth questioning.** care–listen is the only connection all three groups drew with the
same sign, yet it comes out `peripheral_link`. Its flow sits just under the high cutoff, and
`bedrock_consensus` requires both ends to be widely recalled, which listen, found only in the hives,
can't be. Roles are relative measurements; read them alongside `n_groups` and `group_signs`.

**Absences.** kin's `absences` include trust: people recall trust readily, but no group put
kin next to it.

**Projection.** `run.projection.merged_variants` records `{"listen": ["listening"]}`, so the merge
stays visible.

With only nine connections, each one moves a percentile by about 11 points, so roles flip easily.
Real maps with dozens of terms give steadier results.

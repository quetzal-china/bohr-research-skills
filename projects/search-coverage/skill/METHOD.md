# Coverage ledger v1.1

Python 3.10+ standard library, no installation, network or services. From the installed skill folder run the following command with a new output path.

```sh
python scripts/audit.py input.json --out coverage.json
```

## Minimal synthetic interface example

Save as input.json. These are invented interface values, not scientific evidence.

```json
{
  "case_id": "demo", "question": "Which known report on tidal variation is retrieved?",
  "reference_version": "reading-list-v1", "baseline_queries": 1,
  "references": [
    {"id":"A","accession":"demo:1","title":"Tidal variation","origin":"reading-list#1","reason":"tidal study"}
  ],
  "sources": {
    "local":{"status":"ok","records":[
      {"accession":"demo:1","title":"Tidal variation","locator":"catalog.csv#row2"}
    ]}
  },
  "queries": [
    {"id":"start","source":"local","fields":["title"],"terms":["tide"]},
    {"id":"repair","source":"local","fields":["title"],"terms":["tidal"]}
  ]
}
```

Illustrative output excerpt

```json
{"reference_count":1,"baseline_hits":[],"recovered":["A"],"residual":[],"observed_gain":1.0}
```

## Adapt actual materials

- Use UTF-8 JSON. Preserve the original references and any additional provenance fields. Each reference needs a unique `id`, `origin`, `reason` and available bibliographic fields. A nonempty `exclude_reason` removes an item before freezing. Keep a known retraction visible with `retracted: true`. Identical normalized DOI entries with compatible metadata collapse into aliases. Compatible aliases supply missing identity fields with per-field origin in matrix.alias_evidence. Retrieved rows never supply reference keys. Conflicting duplicate DOI entries and repeated other strong keys require resolution first. Reconcile reference duplicates without DOI manually. Hashing the ordered reference array detects changes across runs.
- Each source is a named snapshot or a single recorded result list. `ok` and `partial` require a records array. Use an empty array for an observed empty result. For a timeout, denial or missing material use `status` such as `timeout`, `denied`, `missing`, with `detail` and no records. Keep available rows from incomplete responses under `partial`. Preserve capture dates, paging, query parameters and failure evidence in the input.
- Each source record needs its original `locator`. Flatten title, first author surname as `author`, integer publication year, DOI and other known IDs. For Crossref use message.title[0], author[0].family, published.date-parts[0][0] and DOI. For Europe PMC retain the result index, title, DOI, PMID and first author where unambiguous. Preserve different date conventions separately. Use a string for each text field. Keep originals available for scrutiny.
- Use only validated IDs. DOI comparisons ignore case, resolver URL and doi prefix. Use numeric PMID, canonical PMCID and stable, namespaced, alphanumeric accession values. Punctuation in non-DOI keys normalizes to spaces. Preserve distinct versions by choosing version-specific IDs and omitting shared work-level IDs from matching. Missing identifiers and unverified title matches stay in review. A shared strong ID with conflicting known metadata triggers review even for likely print/online differences. Record any later human decisions separately. Do not silently rewrite the originals.
- Ordered queries have distinct IDs. The first `baseline_queries` form the starting union. Local mode matches ANY nonempty term as a normalized substring in ANY selected field. Unicode NFKC, case folding and punctuation-to-space normalization apply. Optional `years:[2010,2014]` is inclusive, evaluated first. Missing fields have their own diagnostic. Inspect substring false positives when screening. Keep stopwords and stemming consistent with actual specifications.
- For previously returned rows give each result list its own source key, then use e.g. `{"id":"Q1","mode":"retained","source":"index-A-page1","expression":"original literal expression"}`. Preserve original database names separately for aggregation. All supplied rows count as retrieved for that query. Never substitute the full corpus in this mode. Query-level gates cannot be inferred for absent records.

## Read the result

`queries` records retrieved candidates, original evidence, identity links, repeated hits, newly recovered IDs and cumulative metrics. `matrix` lists each reference's decision history including matching records that failed a local predicate. `hits_by_source` lists confirmed IDs by source key. Count only unique IDs across sources. A query that returned nothing can still have zero gain. Check `reference_sha256` and `replay_sha256` against a repeated run. Preserve both manifests when comparing strategies.

`partial` flags incomplete sources or unresolved issues. Zero observed hits on a failed request do not establish zero true coverage. If all sources failed, describe the requested search as unevaluable. Empty eligible sets produce null fractions. `complete_local_replay` describes execution and does not assert full recall. The helper uses a monotonic cumulative union. Run separately for replacements, withdrawals or policy changes. A failed request leaves the cumulative observed union unchanged. Its measurement is unavailable, with null query_coverage and marginal_gain. A successful empty response has measurable zero hits. With no usable initial search, recovered and observed_gain are null. Inspect first_seen_after_baseline for later observations without assuming recovery. With no usable follow-up, observed_gain is null. Partial responses measure only retained rows.

Invalid manifests or existing output paths fail without overwriting a report. Correct the input or select a fresh destination. The helper does not parse PDFs, estimate population recall, call databases, resolve ambiguous reports automatically or replace case-specific screening.

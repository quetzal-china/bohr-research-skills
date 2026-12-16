# Coverage ledger v1.2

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

- Use UTF-8 JSON. Preserve the original references and any additional provenance fields. Each reference needs a unique `id`, `origin`, `reason` and available bibliographic fields. A nonempty `exclude_reason` removes an item before freezing. Keep a known retraction visible with `retracted: true`. Identical normalized DOI entries with compatible metadata collapse into aliases. Compatible aliases supply missing identity fields with per-field origin in matrix.alias_evidence. Retrieved rows never supply reference keys. Keep conflicting sources intact. Check references without DOI manually for duplicates. Keep distinct stable input IDs for each source row. Hashing the ordered reference array detects changes across runs.
- Each source is a named snapshot or a single recorded result list. `ok` and `partial` require a records array. Use an empty array for an observed empty result. For a timeout, denial or missing material use `status` such as `timeout`, `denied`, `missing`, with `detail` and no records. Keep available rows from incomplete responses under `partial`. Preserve capture dates, paging, query parameters and failure evidence in the input.
- Each source record needs its original `locator`. Flatten title, first author surname as `author`, integer publication year, DOI and other known IDs. For Crossref use message.title[0], author[0].family, published.date-parts[0][0] and DOI. For Europe PMC retain the result index, title, DOI, PMID and first author where unambiguous. Preserve different date conventions separately. Use a string for each text field. Keep originals available for scrutiny.
- Use only validated IDs. DOI comparisons ignore case, resolver URL and doi prefix. Use numeric PMID, canonical PMCID and stable, namespaced, alphanumeric accession values. Punctuation in non-DOI keys normalizes to spaces. Preserve distinct versions by choosing version-specific IDs and omitting shared work-level IDs from matching. Missing identifiers and unverified title matches stay in review. A shared strong ID with conflicting known metadata triggers review even for likely print/online differences. Record any later human decisions separately. Do not silently rewrite the originals.
- Ordered queries have distinct IDs. The first `baseline_queries` form the starting union. Local mode matches ANY nonempty term as a normalized substring in ANY selected field. Unicode NFKC, case folding and punctuation-to-space normalization apply. Optional `years:[2010,2014]` is inclusive, evaluated first. Missing fields have their own diagnostic. Inspect substring false positives when screening. Keep stopwords and stemming consistent with actual specifications.
- For previously returned rows give each result list its own source key, then use e.g. `{"id":"Q1","mode":"retained","source":"index-A-page1","expression":"original literal expression"}`. Preserve original database names separately for aggregation. All supplied rows count as retrieved for that query. Never substitute the full corpus in this mode. Query-level gates cannot be inferred for absent records.

## Resolve disagreements without losing the rest of the audit

The default denominator counts each normalized DOI once and each DOI-less row once. This is an accounting convention. A disputed DOI does not establish that the registrations represent one paper. Use another unit when the protocol requires it, recording the crosswalk before comparing search strategies.

- Compatible records can supply missing fields. Different observed values of title, author, year or strong IDs within one DOI put that whole unit on hold. An identical title alone does not join records. Distinct DOI units connected by a shared PMID, PMCID or accession stay separate and pending. Review their shared component together. No queried row can resolve a conflict in the independent reference list.
- Rows with an exclusion reason appear in `excluded`. Fully excluded units do not enter N. A DOI with conflicting include/exclude instructions remains pending in N. For each pending unit, inspect `pending_references` for disputed fields, common identifiers, member records, decision status and original locators. Formula markup versus plain text can produce a title disagreement. Check the publication and issue before adjudicating. Save the decision and original evidence in a newly versioned reference list and rerun both query plans against it.
- `reference_count` is N. Let U be the number of pending reference units, including each affected slot only once. At each step M is the size of `covered`. The rest K = N − M − U includes unreturned and candidate-only uncertainties. At the end see `other_unconfirmed` for K. `missed` and `residual` include U for compatibility. Do not label all of them search failures. `pending_returned` lists the review units with candidates in that query.
- `coverage` is the confirmed share M/N. `omission` is its complement. The conditional M/(N−U) uses only resolved reference slots and is null when that denominator vanishes. Display it only with N, U/N, `resolved_count` and `identity_interval` [M/N, (M+U)/N]. This sensitivity range varies only the credit assigned to the U disputed units, assuming fixed N and fixed remaining decisions. It says nothing about unseen records, failed services, or population recall. Without any usable search do not interpret cumulative counters as an estimate.
- Use `unit_key` and `confirmed_keys` for comparisons across input order. The first compatible row supplies a local display ID. Member ordering and query execution order can change display labels and attribution of new hits.

## Read the result

`queries` records retrieved candidates, original evidence, identity links, repeated hits, newly recovered IDs and cumulative metrics. `matrix` lists each reference's decision history including matching records that failed a local predicate. `hits_by_source` lists confirmed IDs by source key. Count only unique IDs across sources. A query that returned nothing can still have zero gain. Check `reference_sha256` and `replay_sha256` against a repeated run. Preserve both manifests when comparing strategies.

`partial` flags incomplete sources or unresolved issues. Zero observed hits on a failed request do not establish zero true coverage. If all sources failed, describe the requested search as unevaluable. Empty eligible sets produce null fractions. `complete_local_replay` describes execution and does not assert full recall. The helper uses a monotonic cumulative union. Run separately for replacements, withdrawals or policy changes. A failed request leaves the cumulative observed union unchanged. Its measurement is unavailable, with null query_coverage and marginal_gain. A successful empty response has measurable zero hits. With no usable initial search, recovered and observed_gain are null. Inspect first_seen_after_baseline for later observations without assuming recovery. With no usable follow-up, observed_gain is null. Partial responses measure only retained rows.

Invalid manifests or existing output paths fail without overwriting a report. Correct the input or select a fresh destination. The helper does not parse PDFs, estimate population recall, call databases, resolve ambiguous reports automatically or replace case-specific screening.

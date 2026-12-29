# Offline replay reference

Input is a UTF-8 JSON manifest. Every query needs an ID unique across the manifest, a source label, and an optional adapter override. Supply the captured request as a string or structured object and the date if known. Paths are relative to the manifest and remain within its directory tree. Keep a failed request without a path and with its observed status and reason. For a truncated page or unknown continuation, set `"complete": false` and describe the observed bound. Query scope and timestamps should come from the actual case evidence.

```json
{
  "case_id": "example-only",
  "question": "Reconcile the supplied publication lookup",
  "queries": [
    {
      "id": "lookup-1",
      "source": "crossref",
      "request": {"method": "GET", "parameters": {"rows": 10}},
      "path": "crossref.json",
      "complete": false
    },
    {
      "id": "lookup-2",
      "source": "europepmc",
      "status": "unavailable",
      "detail": "Example source failure"
    }
  ]
}
```

| Adapter | Response layout | Mapped fields |
|---|---|---|
| `crossref` | `message.items[]` or a single `message` work | DOI, title, authors, published then issued year, journal, URL, type |
| `openalex` | One work or `results[]` | Work ID, DOI, title, author display names, publication year, primary venue, landing and PDF URLs, type, retraction flag |
| `europepmc` | `resultList.result[]` | DOI, PMID, PMCID, title, author string, year, journal, available type list |
| `publisher` | Object of HTML citation meta names to ordered arrays of contents | DOI, PMID, title, authors, journal, publication date or citation date, URL |
| `normalized` | `records[]` with lowercase field names | DOI, PMID, PMCID, title, authors, journal, year, URL, type |

The helper accepts local snapshots only. For OpenAlex, set source or adapter to `openalex`. Use primary_location.raw_source_name then source.display_name. Keep the publisher's citation_conference_title and Crossref proceedings-article container in `proceedings`, separate from `journal`. Other containers may appear under `container_title`. The optional `pdf_url` field records a link, not full-text access. Read `is_retracted` as the source's boolean observation at capture. Missing or false does not independently clear a paper. Optional columns enter the coverage table when observed. An OpenAlex W ID can connect repeated rows without DOI. A shared title alone stays in review.

If Crossref message.total-results, Europe PMC hitCount or OpenAlex meta.count exceeds the page size, inspect `query_log[].page_scope`. A short page defaults to partial. Supply `complete: true` only after verifying all required pages for that query are retained. This override preserves the reported bound. Repeated rows and approximate counts preclude subtracting the page size to estimate unique missed papers.

Capture volume and issue separately. Compare Crossref page and Europe PMC pageInfo under `page_info` with publisher `first_page` and `last_page`. They may contain article numbers. Never expand a single page label to an invented range. For type prefer Crossref's document class to publisher editorial labels and retain both.

For incremental imports, pass the earlier manifest via `--previous`. The optional comparison lists stable keys observed only on each side and source or selected-field changes for shared keys. Inspect the earlier replay separately for its exact values. Unresolved rows have separate lists, as query-local labels can change. An identifier upgrade, revised query or a missing page can change observed keys. Do not infer that a paper was withdrawn.

A normalized row derived from another file can carry an `original_locator` such as `{"path":"source.json","pointer":"/hits/7"}`. The script records it alongside the returned field observation. Use `original_field_locators` to carry field-specific references, e.g. `{"doi":{"path":"source.json","pointer":"/hits/7/DOI"}}`. Each mapped observation passes through its own `original_field_locator`. Verify these supplied references against the original before delivery.

Version-specific arXiv abs, pdf and html URLs distinguish explicit revisions within shared DOI, PMID and PMCID groups. Different revisions and unversioned rows remain separate for review (`review_revision`). The revision suffix in `work_id` identifies the retained version. Counts measure reconciled records, not independent studies. Other version schemes require manual review.

Every query records the status of the replay, retained file hash where available, and valid row count. Every selected field retains the source label, query ID, response path, JSON pointer and raw value. Default preference for display fields is publisher, Crossref, Europe PMC, then OpenAlex. Crossref leads for DOI, and Europe PMC for PMID and PMCID. Unknown source labels follow known sources. Publisher metadata can have its own gaps or errors. Field differences are literal normalized value differences, which can include harmless display variants.

The query log attaches any supplied pagination and errors as-is. Source counts are computed over covered snapshots and cannot be interpreted as coverage of a live index. `complete` denotes a completed local replay with no identified source or identity-review gap. `empty` denotes successful observed responses with no rows. `partial` denotes a source or identity-review gap. A malformed manifest exits with code 2.

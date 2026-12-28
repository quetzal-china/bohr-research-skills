# Literature Watch — Adversarial Edge-Case Playbook

| Adversarial Trap | Detection Cue (`diff_watch.py`) | Required Handling |
| --- | --- | --- |
| **Backfill misclassified as newly published** | `first_observed_backfill` (`pub_date < window_start`) | Separate newly indexed historical papers from truly newly published papers; never inflate new-publication counts with backfill. |
| **Preprint-to-journal DOI lineage split** | `preprint_to_published` via `preprint_doi` / `arxiv_base` / `normalized_title` | Link journal upgrade to its baseline preprint instead of double-counting as a brand-new independent study. |
| **Silent retraction or erratum update** | `retraction_or_erratum` bucket | Surface status transitions (`published -> retracted/erratum`) at top priority before citing or recommending. |
| **Timezone / date-cutoff off-by-one** | `boundary_cutoff_alerts` (`tz_day_shifted=true` or `utc_date == window_start/end`) | Normalize timestamps to UTC before window comparison and disclose boundary-day items explicitly. |
| **Partial or truncated feed masked as complete** | `source_gaps` (`status != ok` or `reported_total > observed_rows`) | Mark run `partial`, list affected source/query IDs, and never treat missing rows as absent from the literature. |

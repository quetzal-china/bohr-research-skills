# Anchor verification

Use a UTF-8 JSON ledger containing "rows". Each row has a stable "id", "claim" references into the manuscript and "source" references into the evidence. Source references can be empty when only metadata is available. Each reference has "file" (relative to the specified root), "quote" (verbatim), and an optional human readback "location" such as the page, heading or table cell.

Convert non-text sources into traceable snapshots, maintaining the original artifact and a mapping from snapshot passages to physical pages or table cells. Use a root containing the selected material copies or snapshots. Example under Harbor:

    PYTHONDONTWRITEBYTECODE=1 python /skills/weekly-skill/scripts/resolve_anchors.py /app/work/anchors.json --root /app/work/snapshots --out /app/work/anchor-check.json

The resolver preserves exact case and punctuation while normalizing whitespace and Unicode composition. It returns a SHA-256 for each actual text snapshot and every character offset in the normalized text. Counts distinguish absent, unique and ambiguous excerpts. Missing or unreadable files yield unavailable. A row resolves if both sides have unique local anchors. Keep weak and unresolved evidence rows and document what would resolve them. A unique quotation must still be interpreted in context, and version, page labels, source quality and reviewer intent require judgment.

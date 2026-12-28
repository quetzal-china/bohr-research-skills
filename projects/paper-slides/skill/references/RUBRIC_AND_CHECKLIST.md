# Paper Slides: Rubric Mapping, Checklist & Minimal Example

## 1. Official Scoring Alignment
| Dimension | Weight | How This Skill Addresses It |
|---|---|---|
| 实际效果 | 40 | One claim per slide, timed talk budget, exact paper figure/table provenance, complementary speaker notes, editable `.pptx` + PDF preview |
| 使用增益 | 25 | 1-command `inspect_inputs.py` inventories template & fig/table refs; `audit_output.py` enforces budget, notes, placeholders & overflow in 1 turn |
| 创新增益 | 15 | Typed-fact arithmetic recomputation & anti-mixing guards (`story.py`), repeated-number export check (`render.py`) |
| 可靠体验 | 10 | Stdlib-only inspector/auditor, stale-export SHA guard, honest `partial` status when renderer unavailable |
| 生态贡献 | 10 | Reusable story compiler, XML slot binder, overflow/budget auditor, checklist, minimal example |

## 2. Paper-to-Slides Checklist
- [ ] **Restructured narrative**: One claim per slide (NOT pasted paper paragraphs); talk seconds sum to budget.
- [ ] **No mixed comparisons**: Every delta/ratio compares values with matching `version`, `source`, `metric`, `scope`, and `unit`.
- [ ] **Paper locators exact**: Figures/tables/quotes trace back to paper; schematic diagrams NOT labeled as experimental data.
- [ ] **Notes add value**: Speaker notes cover transitions, caveats, timing, and Q&A backups (present for every content slide).
- [ ] **Template & render checked**: No `[[marker]]`/`TODO` leftovers, no off-canvas shapes, real PDF/PNG preview verified (or `partial` recorded).

## 3. Minimal Invocation Example (Illustrative Only — Not a Test Case)
```bash
python /skills/weekly-skill/scripts/inspect_inputs.py /input --out /app/work/inventory.json
python /skills/weekly-skill/story.py /skills/weekly-skill/facts.json /skills/weekly-skill/outline.json /app/work/plan.json
python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json --pptx /app/output/talk.pptx --pdf /app/output/talk.pdf --budget-seconds 300
```

## Adversarial Edge-Case Checklist (Round-4 Hardening)

| Adversarial Trap | Detection Cue (`audit_output.py`) | Required Handling |
| --- | --- | --- |
| **Missing core scientific talk pillar** | `missing_recommended_talk_sections` (`problem`/`method`/`results`/`limitations`/`takeaways`) | Ensure the deck covers motivation, method, key results, honest limitations, and concrete takeaways within the time budget. |
| **Unreferenced key paper figures/tables** | `paper_figures_or_tables_not_referenced_in_deck` | Ground key quantitative slides in the paper's actual PDF/Markdown Figure/Table numbers and verify zero fabricated digits. |
| **Overlapping shapes or unreadable font** | `overlapping_shape_pairs > 0` or `tiny_font_runs > 0` | Keep body text `>= 12–14 pt`, avoid overlapping non-background shapes, and visually inspect rendered PDF pages. |
| **Pacing overrun / verbatim-copied notes** | `speaking pace > 3.2 w/s` or `duplicate_notes_slides > 0` | Write concise complementary speaker notes sized to ~2.0–2.5 words/sec matching each slide's allocated seconds. |

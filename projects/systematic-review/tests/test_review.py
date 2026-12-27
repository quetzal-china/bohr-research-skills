import json
import math
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "skill" / "scripts"), str(ROOT / "examples"), str(ROOT / "tools")]
from darcy_case import packet
from independent_check import verify
from pack_check import check
from review import (
    assemble,
    chi2_sf,
    dersimonian_laird,
    ingest_and_deduplicate,
    load_bibliographic_file,
    render,
    verify_prisma_conservation,
)


def test_source_review_and_relational_audit():
    case = packet()
    out = assemble(case)
    assert out["flow"]["retrieved_records"]["count"] == 9
    assert out["flow"]["duplicate_records"]["ids"] == ["R-FNO-AGAIN"]
    assert out["flow"]["alternate_version_records"]["ids"] == ["R-FNO-V1"]
    assert out["flow"]["full_pending_reports"]["ids"] == ["PILNO"]
    assert out["flow"]["included_reports"]["ids"] == ["FNO", "PDE", "UNO", "PINO", "DELFT"]
    assert verify(case, out) == {"flow_checks": 12, "groups_checked": 10,
                                 "rows_if_mistaken_for_studies": 22, "included_studies": 5}


def test_csv_like_id_inversion_is_independently_detected():
    case = packet()
    out = assemble(case)
    out["flow"]["alternate_version_records"]["ids"] = ["R-FNO-AGAIN"]
    with pytest.raises(ValueError, match="Independent flow check disagrees"):
        verify(case, out)


def test_pino_eligible_table_and_reporting_qualification():
    out = assemble(packet())
    assert out["evidence_matrix"]["PI-2X"]["intervention_value"] == 1.56
    assert out["evidence_matrix"]["PI-2X"]["comparator_value"] == 9.01
    assert out["reports"]["PINO"]["full_screen"]["decision"] == "include"
    assert any(change.get("previous") == "exclude" and change.get("current") == "include"
               for change in out["change_records"])


def test_pending_material_cannot_be_resolved_without_reading():
    case = packet()
    full = case["reports"][-1]["full_screen"]
    full.update(decision="include", rule_id="F1")
    with pytest.raises(ValueError, match="only verified full text"):
        assemble(case)


def test_pending_status_requires_honest_summary():
    case = packet()
    case["status"] = "completed"
    with pytest.raises(ValueError, match="honest partial"):
        assemble(case)


def test_version_is_not_a_duplicate():
    case = packet()
    case["records"][2]["duplicate_of"] = "R-FNO"
    with pytest.raises(ValueError, match="same version"):
        assemble(case)


def test_excluded_report_cannot_supply_extractions():
    case = packet()
    case["evidence"][0]["report_id"] = "REVIEW"
    with pytest.raises(ValueError, match="not from an included report"):
        assemble(case)


def test_heterogeneous_rows_cannot_be_filed_as_conflict():
    case = packet()
    case["summaries"].append({"id": "bad", "scope": "Darcy",
                              "finding": "Purported conflict", "kind": "conflict",
                              "evidence_ids": ["PDE-1", "DE-OOD-400-RES"]})
    with pytest.raises(ValueError, match="comparable groups and independent"):
        assemble(case)


def test_reprinted_result_does_not_count_as_new_original_study():
    case = packet()
    reused = {**case["evidence"][0], "id": "repeat", "report_id": "UNO", "record_id": "R-UNO",
              "origin_type": "reused", "original_locator": "FNO Table 4"}
    case["evidence"].append(reused)
    out = assemble(case)
    group = next(row for row in out["synthesis_groups"] if "repeat" in row["evidence_ids"])
    assert group["original_studies"] == ["S-FNO"]
    assert verify(case, out)["included_studies"] == 5


def test_missing_run_can_write_without_data():
    case = packet()
    case.update(status="missing_material", records=[], reports=[], quality=[], evidence=[])
    case["summaries"] = [case["summaries"][-2]]
    out = assemble(case)
    assert out["flow"]["full_reports_read"]["count"] == 0
    assert "missing_material" in render(out)


def test_cli_write(tmp_path):
    ledger = tmp_path / "ledger.json"
    ledger.write_text(json.dumps(packet()), encoding="utf-8")
    output = tmp_path / "output"
    subprocess.run([sys.executable, "-B", str(ROOT / "skill" / "scripts" / "review.py"),
                    str(ledger), "--out", str(output)], check=True)
    assert json.loads((output / "review.json").read_text(encoding="utf-8"))["case_id"] == packet()["case_id"]
    assert (output / "review.md").is_file()


def test_upload_capacity_and_encoding(tmp_path):
    assert check(ROOT / "skill")[0] == []
    (tmp_path / "invalid.txt").write_bytes(b"\xff")
    (tmp_path / "oversize.txt").write_bytes(b"." * 500_001)
    errors = check(tmp_path)[0]
    assert "invalid.txt is not UTF-8" in errors
    assert "oversize.txt is larger than 500 KB" in errors


def test_ingest_dedup_multi_format_exact_vs_same_study(tmp_path):
    csv_file = tmp_path / "scopus.csv"
    csv_file.write_text(
        "id,title,authors,year,doi,pmid,venue,url,notes\n"
        "SC-1,Fourier Neural Operator for Parametric PDEs,\"Li, Zongyi; Kovachki, N.\",2021,10.1234/fno.iclr.2021,,ICLR 2021,https://example.org/fno-iclr,\n"
        "SC-2,Effect of Drug Alpha on Systolic Blood Pressure,\"Smith, Jane; Doe, A.\",2023,10.1000/alpha.2023,38123456,Lancet,https://example.org/alpha,Trial NCT04123456\n"
        "SC-3,Erratum: Effect of Drug Alpha on Systolic Blood Pressure,\"Smith, Jane\",2024,10.1000/alpha.2024.err,,Lancet,https://example.org/alpha-err,\n",
        encoding="utf-8",
    )
    bib_file = tmp_path / "arxiv.bib"
    bib_file.write_text(
        "@misc{li2020fno_v1,\n"
        "  title = {Fourier Neural Operator for Parametric {PDEs}},\n"
        "  author = {Zongyi Li and Nikola Kovachki},\n"
        "  year = {2020},\n"
        "  eprint = {2010.08895v1},\n"
        "  archivePrefix = {arXiv},\n"
        "  url = {https://arxiv.org/abs/2010.08895v1}\n"
        "}\n"
        "@misc{li2021fno_v3,\n"
        "  title = {Fourier Neural Operator for Parametric {PDEs}},\n"
        "  author = {Zongyi Li and Nikola Kovachki},\n"
        "  year = {2021},\n"
        "  eprint = {2010.08895v3},\n"
        "  archivePrefix = {arXiv},\n"
        "  url = {https://arxiv.org/abs/2010.08895v3}\n"
        "}\n",
        encoding="utf-8",
    )
    ris_file = tmp_path / "pubmed.ris"
    ris_file.write_text(
        "TY  - JOUR\n"
        "ID  - PM-1\n"
        "TI  - Effect of Drug Alpha on Systolic Blood Pressure\n"
        "AU  - Smith, Jane\n"
        "AU  - Doe, Alex\n"
        "PY  - 2023\n"
        "DO  - https://doi.org/10.1000/ALPHA.2023\n"
        "PM  - PMID:38123456\n"
        "JO  - Lancet\n"
        "ER  -\n"
        "TY  - JOUR\n"
        "ID  - PM-2\n"
        "TI  - Five-Year Cardiovascular Outcomes of Drug Alpha\n"
        "AU  - Smith, Jane\n"
        "PY  - 2025\n"
        "DO  - 10.1000/alpha.5yr.2025\n"
        "JO  - NEJM\n"
        "AB  - Extended follow-up of NCT04123456 randomized cohort.\n"
        "ER  -\n",
        encoding="utf-8",
    )
    json_file = tmp_path / "extra.json"
    json_file.write_text(
        json.dumps([
            {
                "id": "ARX-DUP",
                "title": "Fourier Neural Operator for Parametric PDEs",
                "authors": "Zongyi Li; Nikola Kovachki",
                "year": 2021,
                "arxiv_id": "arXiv:2010.08895v3",
                "url": "https://arxiv.org/pdf/2010.08895v3",
            }
        ]),
        encoding="utf-8",
    )
    tsv_file = tmp_path / "extra.tsv"
    tsv_file.write_text(
        "id\ttitle\tauthors\tyear\tvenue\n"
        "TSV-1\tIndependent Benchmark Study\tChen, Wei\t2024\tJMLR\n"
        "TSV-2\tIndependent Benchmark Study!\tWei Chen\t2024\tJMLR\n",
        encoding="utf-8",
    )

    out_dir = tmp_path / "dedup-out"
    subprocess.run(
        [
            sys.executable, "-B", str(ROOT / "skill" / "scripts" / "review.py"),
            "ingest-dedup", str(csv_file), str(bib_file), str(ris_file), str(json_file), str(tsv_file),
            "--out", str(out_dir),
        ],
        check=True,
    )
    log = json.loads((out_dir / "dedup_log.json").read_text(encoding="utf-8"))
    md = (out_dir / "dedup_log.md").read_text(encoding="utf-8")
    by_id = {r["canonical_record_id"]: r for r in log["records"]}

    assert log["summary"]["raw_records"] == 10
    assert log["summary"]["exact_duplicates_removed"] == 3
    assert log["summary"]["unique_records_after_dedup"] == 7
    assert log["summary"]["alternate_version_records"] == 1
    assert log["summary"]["distinct_reports"] == 6
    assert log["summary"]["study_clusters"] == 3
    assert log["summary"]["multi_report_studies"] == 2

    # Exact duplicates carry exact source targets & bases
    assert by_id["PM-1"]["duplicate_of"] == "SC-2"
    assert by_id["PM-1"]["match_basis"] == "exact_doi"
    assert by_id["ARX-DUP"]["duplicate_of"] == "li2021fno_v3"
    assert by_id["ARX-DUP"]["match_basis"] == "exact_arxiv_version"
    assert by_id["TSV-2"]["duplicate_of"] == "TSV-1"
    assert by_id["TSV-2"]["match_basis"] == "exact_title_author_year"

    # Preprint + published paper share study_id but are distinct reports (not exact duplicates)
    assert by_id["li2020fno_v1"]["duplicate_of"] is None
    assert by_id["li2020fno_v1"]["study_id"] == by_id["SC-1"]["study_id"]
    assert by_id["li2020fno_v1"]["report_id"] != by_id["SC-1"]["report_id"]
    assert by_id["li2020fno_v1"]["relation_to_primary"] == "same_study_preprint_published_pair"

    # arXiv v3 is alternate version of v1 (same report_id & same study_id, not exact duplicate)
    assert by_id["li2021fno_v3"]["duplicate_of"] is None
    assert by_id["li2021fno_v3"]["report_id"] == by_id["li2020fno_v1"]["report_id"]
    assert by_id["li2021fno_v3"]["relation_to_primary"] == "alternate_version_same_report"

    # Erratum and 5-year follow-up share study_id with main trial SC-2, distinct reports
    assert by_id["SC-3"]["study_id"] == by_id["SC-2"]["study_id"]
    assert by_id["SC-3"]["report_id"] != by_id["SC-2"]["report_id"]
    assert by_id["SC-3"]["relation_to_primary"] == "same_study_erratum_or_correction"
    assert by_id["PM-2"]["study_id"] == by_id["SC-2"]["study_id"]
    assert by_id["PM-2"]["report_id"] != by_id["SC-2"]["report_id"]
    assert by_id["PM-2"]["relation_to_primary"] == "same_study_shared_trial_id:NCT04123456"
    assert "SC-1" in md and "PM-2" in md


def test_chi2_sf_analytical_accuracy():
    for q in (0.1, 1.0, 3.84145882, 6.6348966, 15.0):
        assert math.isclose(chi2_sf(q, 1), math.erfc(math.sqrt(q / 2.0)), rel_tol=1e-9, abs_tol=1e-12)
        assert math.isclose(chi2_sf(q, 2), math.exp(-q / 2.0), rel_tol=1e-9, abs_tol=1e-12)


def _rct_ledger(with_high_het=False, include_reused=False, include_dual_reviews=False):
    # Three independent RCT studies (plus optional multi-report of S1 and optional excluded/pending reports)
    effects = [(-6.0, 6.0, 50, -1.0, 6.0, 50), (-5.0, 5.5, 60, -1.0, 5.5, 60), (-7.0, 6.5, 45, -1.5, 6.5, 45)]
    if with_high_het:
        effects = [(-12.0, 3.0, 80, -1.0, 3.0, 80), (-1.0, 3.0, 80, -1.0, 3.0, 80), (-6.0, 3.0, 80, -1.0, 3.0, 80)]

    def screen_block(stage, decision, rule_id, reason, locator, access=None, disagree=False):
        block = {"decision": decision, "rule_id": rule_id, "reason": reason, "reviewer": "Lead", "locator": locator}
        if access is not None:
            block["access"] = access
        if include_dual_reviews:
            if disagree:
                alt_dec = "exclude" if decision in {"retain", "include"} else "retain"
                alt_rule = "T2" if stage == "title" and alt_dec == "exclude" else ("F2" if stage == "full" else "T1")
                block["reviews"] = [
                    {"reviewer": "R1", "decision": decision, "rule_id": rule_id, "reason": reason},
                    {"reviewer": "R2", "decision": alt_dec, "rule_id": alt_rule, "reason": "Initial disagreement"},
                ]
                block["adjudicator"] = "Senior Reviewer"
                block["adjudication_note"] = "Resolved by full protocol clause check."
            else:
                block["reviews"] = [
                    {"reviewer": "R1", "decision": decision, "rule_id": rule_id, "reason": reason},
                    {"reviewer": "R2", "decision": decision, "rule_id": rule_id, "reason": reason},
                ]
        return block

    records = [
        {"id": "R1", "report_id": "P1", "search_id": "Q1", "title": "RCT 1", "version": "v1", "url": "https://example.org/1"},
        {"id": "R1-DUP", "report_id": "P1", "search_id": "Q1", "title": "RCT 1", "version": "v1", "url": "https://example.org/1", "duplicate_of": "R1"},
        {"id": "R2", "report_id": "P2", "search_id": "Q1", "title": "RCT 2", "version": "v1", "url": "https://example.org/2"},
        {"id": "R3", "report_id": "P3", "search_id": "Q1", "title": "RCT 3", "version": "v1", "url": "https://example.org/3"},
        {"id": "R4", "report_id": "P4", "search_id": "Q1", "title": "Wrong Comparator Study", "version": "v1", "url": "https://example.org/4"},
    ]
    reports = [
        {"id": "P1", "study_id": "S1", "primary_record": "R1", "label": "Trial 1",
         "title_screen": screen_block("title", "retain", "T1", "Eligible RCT", "Abstract"),
         "full_screen": screen_block("full", "include", "F1", "Meets all PICO", "Table 2", "read", disagree=True)},
        {"id": "P2", "study_id": "S2", "primary_record": "R2", "label": "Trial 2",
         "title_screen": screen_block("title", "retain", "T1", "Eligible RCT", "Abstract"),
         "full_screen": screen_block("full", "include", "F1", "Meets all PICO", "Table 1", "read")},
        {"id": "P3", "study_id": "S3", "primary_record": "R3", "label": "Trial 3",
         "title_screen": screen_block("title", "retain", "T1", "Eligible RCT", "Abstract"),
         "full_screen": screen_block("full", "include", "F1", "Meets all PICO", "Table 3", "read")},
        {"id": "P4", "study_id": "S4", "primary_record": "R4", "label": "Excluded Comparator",
         "title_screen": screen_block("title", "retain", "T1", "Potential RCT", "Abstract"),
         "full_screen": screen_block("full", "exclude", "F2", "No placebo arm", "Methods p4", "read")},
    ]
    quality = []
    evidence = []
    for idx, (m1, sd1, n1, m2, sd2, n2) in enumerate(effects, 1):
        quality.extend([
            {"report_id": f"P{idx}", "record_id": f"R{idx}", "dimension": "randomization",
             "judgment": "met", "location": f"Methods p{idx}", "rationale": "Central block randomization."},
            {"report_id": f"P{idx}", "record_id": f"R{idx}", "dimension": "missing_outcome",
             "judgment": "met", "location": f"CONSORT Fig 1", "rationale": "<5% attrition."},
        ])
        evidence.append({
            "id": f"E{idx}", "report_id": f"P{idx}", "record_id": f"R{idx}",
            "origin_study": f"S{idx}", "origin_type": "original",
            "outcome": "SBP change", "metric": "Mean difference", "design": "Parallel RCT", "unit": "mmHg",
            "conditions": "12-week double-blind RCT", "location": f"Table {idx} / p{idx + 2}",
            "intervention": "Drug A", "comparator": "Placebo",
            "intervention_value": m1, "comparator_value": m2,
            "intervention_sd": sd1, "intervention_n": n1,
            "comparator_sd": sd2, "comparator_n": n2,
            "effect_measure": "MD",
        })
    if include_reused:
        evidence.append({
            **evidence[0],
            "id": "E1-REUSED", "report_id": "P3", "record_id": "R3",
            "origin_study": "S1", "origin_type": "reused", "original_locator": "Trial 1 Table 1",
        })
    return {
        "case_id": "rct-sbp-meta-test",
        "status": "completed",
        "protocol": {
            "version": "1.0",
            "pico": {"P": "Hypertensive adults", "I": "Drug A", "C": "Placebo", "O": "SBP change (mmHg)"},
            "question": "Does Drug A reduce SBP vs placebo in 12-week parallel RCTs?",
            "scope": "Parallel RCTs 2020-2026",
            "stop_rule": "Screen all identified records",
            "rules": [
                {"id": "T1", "stage": "title", "decision": "retain", "reason": "Potential RCT"},
                {"id": "T2", "stage": "title", "decision": "exclude", "reason": "Non-RCT"},
                {"id": "F1", "stage": "full", "decision": "include", "reason": "Eligible RCT with placebo"},
                {"id": "F2", "stage": "full", "decision": "exclude", "reason": "No placebo arm"},
            ],
            "searches": [
                {"id": "Q1", "database": "PubMed", "date": "2026-12-20",
                 "query": "(Drug A[tiab]) AND (hypertension[MeSH])", "filters": "RCT, 2020-2026", "status": "observed"}
            ],
            "quality_dimensions": ["randomization", "missing_outcome"],
        },
        "records": records,
        "reports": reports,
        "quality": quality,
        "evidence": evidence,
        "summaries": [
            {"id": "SUM1", "scope": "SBP change", "finding": "Drug A reduces SBP relative to placebo.", "kind": "supported",
             "evidence_ids": ["E1", "E2", "E3"]}
        ],
        "uncertainty": {"coverage": "Three trials only", "bias": "Low RoB", "gaps": "Long-term outcomes pending"},
    }


def test_comparability_gated_dl_meta_analysis_and_reused_exclusion():
    clean = assemble(_rct_ledger(with_high_het=False, include_reused=False, include_dual_reviews=True))
    with_reused = assemble(_rct_ledger(with_high_het=False, include_reused=True, include_dual_reviews=True))

    g_clean = clean["synthesis_groups"][0]
    g_reused = with_reused["synthesis_groups"][0]
    assert g_clean["pooling_eligible"] is True
    assert g_clean["aggregation"] == "meta_analysis_dl"
    assert g_clean["pooled_estimate"]["k_studies"] == 3
    assert g_clean["pooled_estimate"]["heterogeneity"]["I2_pct"] == 0.0
    assert math.isclose(sum(w["fe_weight_pct"] for w in g_clean["pooled_estimate"]["study_weights"]), 100.0, abs_tol=0.1)
    assert g_clean["pooled_estimate"]["random_effects_dl"]["estimate"] < -4.0

    # Reused row must NOT alter pooled estimate or study count
    assert g_reused["pooled_estimate"] == g_clean["pooled_estimate"]
    assert g_reused["narrative_summary"]["reused_extractions_excluded_from_pooling"] == ["E1-REUSED"]

    # PRISMA audit & dual-screening summary checks
    audit = clean["prisma_audit"]
    assert audit["conservation_passed"] is True
    assert audit["counts"]["excluded_fulltext"] == 1
    assert audit["excluded_fulltext_by_reason"][0]["rule_id"] == "F2"
    assert audit["dual_screening"]["full"]["dual_screened_count"] == 4
    assert audit["dual_screening"]["full"]["disagreement_report_ids"] == ["P1"]
    assert audit["dual_screening"]["full"]["agreement_rate"] == 0.75

    # Markdown report includes PRISMA table, RoB matrix, and pooled DL table
    md = render(clean)
    assert "Random-Effects (DerSimonian-Laird)" in md
    assert "PRISMA-2020 守恒校验" in md
    assert "偏倚风险矩阵" in md
    assert "双人筛选一致性与分歧标记" in md


def test_high_heterogeneity_warning_and_incomparability_gates():
    high_het = assemble(_rct_ledger(with_high_het=True))
    g_het = high_het["synthesis_groups"][0]
    assert g_het["aggregation"] == "meta_analysis_dl_high_heterogeneity"
    assert g_het["pooled_estimate"]["heterogeneity"]["I2_pct"] >= 75.0
    assert "heterogeneity_warning" in g_het

    # Mixed subgroup blocks pooling cleanly with explicit reason
    mixed = _rct_ledger(with_high_het=False)
    mixed["evidence"][0]["subgroup"] = "elderly"
    mixed["evidence"][1]["subgroup"] = "young"
    out_mixed = assemble(mixed)
    g_mixed = out_mixed["synthesis_groups"][0]
    assert g_mixed["pooling_eligible"] is False
    assert g_mixed["aggregation"] == "descriptive_only"
    assert g_mixed["pooled_estimate"] is None
    assert any("mixed_subgroup" in r for r in g_mixed["incomparability_reasons"])

    # Missing variance blocks pooling cleanly
    no_var = _rct_ledger(with_high_het=False)
    del no_var["evidence"][2]["intervention_sd"]
    out_novar = assemble(no_var)
    g_novar = out_novar["synthesis_groups"][0]
    assert g_novar["pooling_eligible"] is False
    assert any("missing_variance_or_se" in r for r in g_novar["incomparability_reasons"])


def test_unadjudicated_dual_screening_disagreement_rejected():
    case = _rct_ledger(include_dual_reviews=True)
    del case["reports"][0]["full_screen"]["adjudicator"]
    del case["reports"][0]["full_screen"]["adjudication_note"]
    with pytest.raises(ValueError, match="requires adjudicator or adjudication_note"):
        assemble(case)


def test_replay_subcommand_cli_and_prisma_tamper_detection(tmp_path):
    case = _rct_ledger()
    ledger = tmp_path / "ledger.json"
    ledger.write_text(json.dumps(case), encoding="utf-8")
    out_dir = tmp_path / "replay-out"
    subprocess.run(
        [sys.executable, "-B", str(ROOT / "skill" / "scripts" / "review.py"), "replay", str(ledger), "--out", str(out_dir)],
        check=True,
    )
    loaded = json.loads((out_dir / "review.json").read_text(encoding="utf-8"))
    assert loaded["prisma_audit"]["conservation_passed"] is True

    # Verify conservation check rejects pending/excluded overlap
    bad_flow = {k: list(v["ids"]) for k, v in loaded["flow"].items()}
    bad_flow["full_pending_reports"] = ["P4"]
    with pytest.raises(ValueError, match="PRISMA conservation failed"):
        verify_prisma_conservation(
            loaded["reports"],
            bad_flow,
            {"title": {"pairs": [], "disagreement_report_ids": []}, "full": {"pairs": [], "disagreement_report_ids": []}},
        )

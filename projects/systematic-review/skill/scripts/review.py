"""PRISMA-2020 systematic review workbench: ingest/dedup, replay audit, and comparability-gated synthesis."""

import argparse
import csv
import json
import math
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

Z_95 = 1.959963984540054
ERRATUM_RE = re.compile(
    r"^(?:erratum|corrigendum|correction(?:\s+to)?|retraction(?:\s+notice)?|addendum|publisher\s+correction|author\s+correction)\s*[:\-–—]?\s*",
    re.I,
)
DOI_RE = re.compile(r"(10\.\d{4,9}/[^\s,;)}\]\"'<>]+)", re.I)
ARXIV_PREFIX_RE = re.compile(
    r"(?:arxiv[:\s/]+|10\.48550/arxiv\.)(\d{4}\.\d{4,5}|[a-z\-]+/\d{7})(v\d+)?",
    re.I,
)
ARXIV_BARE_RE = re.compile(r"\b(\d{4}\.\d{4,5}|[a-z\-]+/\d{7})(v\d+)?\b", re.I)
TRIAL_ID_RE = re.compile(
    r"\b(NCT\d{8}|ISRCTN\d{5,}|ChiCTR[A-Za-z0-9\-]{6,}|ACTRN\d{14}|EUCTR\d{4}-\d{6}-\d{2}|CRD\d{11})\b",
    re.I,
)
PREPRINT_HINTS = (
    "arxiv", "biorxiv", "medrxiv", "chemrxiv", "ssrn", "research square",
    "preprint", "techrxiv", "psyarxiv", "eartharxiv", "osf preprints",
)
YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")


def insist(condition, message):
    if not condition:
        raise ValueError(message)


def written(record, *fields):
    for field in fields:
        value = record[field]
        insist(isinstance(value, str) and value.strip(), f"Missing text: {field}")


def index(rows):
    result = {}
    insist(isinstance(rows, list), "Expected an array of records")
    for row in rows:
        written(row, "id")
        key = row["id"]
        insist(key not in result, f"Duplicate ID {key}")
        result[key] = row
    return result


# ---------------------------------------------------------------------------
# Pure-stdlib statistical helpers (chi-square survival, Cohen's kappa, DL MA)
# ---------------------------------------------------------------------------


def _gamma_p_series(a, x):
    ap = a
    term = 1.0 / a
    total = term
    for _ in range(500):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) <= abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_cf(a, x):
    fpmin = 1e-300
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b if abs(b) > fpmin else 1.0 / fpmin
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) <= 1e-14:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi2_sf(q_stat, df):
    """Upper-tail p-value P(Chi2_df >= q_stat) using pure stdlib."""
    if df <= 0:
        return 1.0
    if q_stat <= 0.0:
        return 1.0
    a = 0.5 * df
    x = 0.5 * q_stat
    if x < a + 1.0:
        return max(0.0, min(1.0, 1.0 - _gamma_p_series(a, x)))
    return max(0.0, min(1.0, _gamma_q_cf(a, x)))


def two_sided_z_p(z_val):
    return math.erfc(abs(z_val) / math.sqrt(2.0))


def cohen_kappa(pairs):
    """Compute observed agreement and Cohen's kappa for a list of (d1, d2) pairs."""
    n = len(pairs)
    if n == 0:
        return None, None
    agree = sum(1 for a, b in pairs if a == b)
    po = agree / n
    cats = sorted({a for a, _ in pairs} | {b for _, b in pairs})
    pe = sum(
        (sum(1 for a, _ in pairs if a == c) / n) * (sum(1 for _, b in pairs if b == c) / n)
        for c in cats
    )
    if 1.0 - pe <= 1e-12:
        kappa = 1.0 if po == 1.0 else 0.0
    else:
        kappa = (po - pe) / (1.0 - pe)
    return round(po, 4), round(kappa, 4)


def _finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def extract_effect_and_variance(row):
    """Extract (effect_size, variance, effect_measure, variance_source) or (None, None, measure, reason)."""
    measure = row.get("effect_measure")
    if "effect_size" in row and row["effect_size"] is not None:
        insist(_finite_number(row["effect_size"]), f'{row["id"]} invalid effect_size')
        y = float(row["effect_size"])
        measure = measure or "reported_effect"
        v, src = _extract_variance_only(row, y)
        return y, v, measure, src

    if row.get("kind", "numeric") != "numeric":
        return None, None, measure or "narrative", "narrative_only_evidence"

    m1 = float(row["intervention_value"])
    m2 = float(row["comparator_value"])
    measure = measure or "MD"

    if measure == "SMD":
        sd1, n1 = row.get("intervention_sd"), row.get("intervention_n")
        sd2, n2 = row.get("comparator_sd"), row.get("comparator_n")
        if all(_finite_number(x) for x in (sd1, n1, sd2, n2)) and n1 >= 2 and n2 >= 2 and sd1 >= 0 and sd2 >= 0:
            df = n1 + n2 - 2
            sp2 = ((n1 - 1) * (sd1 ** 2) + (n2 - 1) * (sd2 ** 2)) / df
            if sp2 > 0:
                sp = math.sqrt(sp2)
                j_corr = 1.0 - 3.0 / (4.0 * df - 1.0)
                g = j_corr * ((m1 - m2) / sp)
                var_g = (n1 + n2) / (n1 * n2) + (g ** 2) / (2.0 * (n1 + n2))
                return g, var_g, "SMD", "arm_sd_n_hedges_g"
        return None, None, "SMD", "missing_arm_sd_or_n_for_smd"

    y = m1 - m2
    v, src = _extract_variance_only(row, y)
    if v is not None:
        return y, v, measure, src
    sd1, n1 = row.get("intervention_sd"), row.get("intervention_n")
    sd2, n2 = row.get("comparator_sd"), row.get("comparator_n")
    if all(_finite_number(x) for x in (sd1, n1, sd2, n2)) and n1 >= 2 and n2 >= 2 and sd1 >= 0 and sd2 >= 0:
        v_md = (sd1 ** 2) / n1 + (sd2 ** 2) / n2
        if v_md > 0:
            return y, v_md, measure, "arm_sd_n"
    return y, None, measure, "missing_variance_or_se"


def _extract_variance_only(row, y):
    if "variance" in row and row["variance"] is not None:
        val = row["variance"]
        insist(_finite_number(val) and val > 0, f'{row["id"]} invalid variance')
        return float(val), "variance"
    if "se" in row and row["se"] is not None:
        val = row["se"]
        insist(_finite_number(val) and val > 0, f'{row["id"]} invalid se')
        return float(val) ** 2, "se"
    if "ci_low" in row and "ci_high" in row and row["ci_low"] is not None and row["ci_high"] is not None:
        lo, hi = row["ci_low"], row["ci_high"]
        insist(_finite_number(lo) and _finite_number(hi) and lo < hi, f'{row["id"]} invalid confidence interval')
        insist(lo <= y <= hi, f'{row["id"]} effect outside reported confidence interval')
        se = (hi - lo) / (2.0 * Z_95)
        return se ** 2, "ci_95"
    return None, "missing_variance_or_se"


def dersimonian_laird(items):
    """Run fixed-effect + DerSimonian-Laird random-effects meta-analysis on [(id, study, y, v), ...]."""
    k = len(items)
    insist(k >= 2, "Meta-analysis requires at least 2 independent studies")
    ws = [1.0 / v for _, _, _, v in items]
    sum_w = sum(ws)
    fe_est = sum(w * y for w, (_, _, y, _) in zip(ws, items)) / sum_w
    fe_se = math.sqrt(1.0 / sum_w)
    fe_z = fe_est / fe_se if fe_se > 0 else 0.0
    fe_p = two_sided_z_p(fe_z)

    q_stat = sum(w * ((y - fe_est) ** 2) for w, (_, _, y, _) in zip(ws, items))
    df = k - 1
    p_q = chi2_sf(q_stat, df)
    i2 = max(0.0, (q_stat - df) / q_stat) * 100.0 if q_stat > 0 else 0.0
    c_denom = sum_w - (sum(w * w for w in ws) / sum_w)
    tau2 = max(0.0, (q_stat - df) / c_denom) if c_denom > 0 else 0.0
    tau = math.sqrt(tau2)

    ws_re = [1.0 / (v + tau2) for _, _, _, v in items]
    sum_w_re = sum(ws_re)
    re_est = sum(w * y for w, (_, _, y, _) in zip(ws_re, items)) / sum_w_re
    re_se = math.sqrt(1.0 / sum_w_re)
    re_z = re_est / re_se if re_se > 0 else 0.0
    re_p = two_sided_z_p(re_z)

    if i2 < 25.0:
        het_level = "low"
    elif i2 < 50.0:
        het_level = "moderate"
    elif i2 < 75.0:
        het_level = "substantial"
    else:
        het_level = "considerable"

    study_weights = [
        {
            "evidence_id": eid,
            "origin_study": study,
            "effect_size": round(y, 6),
            "se": round(math.sqrt(v), 6),
            "variance": round(v, 8),
            "fe_weight_pct": round(100.0 * w_fe / sum_w, 2),
            "re_weight_pct": round(100.0 * w_re / sum_w_re, 2),
        }
        for (eid, study, y, v), w_fe, w_re in zip(items, ws, ws_re)
    ]
    return {
        "k_studies": k,
        "fixed_effect": {
            "estimate": round(fe_est, 6),
            "se": round(fe_se, 6),
            "ci_low": round(fe_est - Z_95 * fe_se, 6),
            "ci_high": round(fe_est + Z_95 * fe_se, 6),
            "z": round(fe_z, 4),
            "p_value": round(fe_p, 6),
        },
        "random_effects_dl": {
            "estimate": round(re_est, 6),
            "se": round(re_se, 6),
            "ci_low": round(re_est - Z_95 * re_se, 6),
            "ci_high": round(re_est + Z_95 * re_se, 6),
            "z": round(re_z, 4),
            "p_value": round(re_p, 6),
        },
        "heterogeneity": {
            "Q": round(q_stat, 4),
            "df": df,
            "p_Q": round(p_q, 6),
            "I2_pct": round(i2, 2),
            "tau2": round(tau2, 8),
            "tau": round(tau, 6),
            "level": het_level,
        },
        "study_weights": study_weights,
    }


def evaluate_synthesis_group(outcome, metric, design, unit, ids, evidence):
    """Check strict comparability gates; run DL meta-analysis only when valid, else structured narrative."""
    rows = [evidence[key] for key in ids]
    origins = sorted({row["origin_study"] for row in rows})
    original_rows = [row for row in rows if row["origin_type"] == "original"]
    reused_ids = [row["id"] for row in rows if row["origin_type"] != "original"]
    original_studies = sorted({row["origin_study"] for row in original_rows})

    reasons = []
    kinds = {row.get("kind", "numeric") for row in original_rows}
    if not original_rows:
        reasons.append("no_original_study_extractions")
    if "narrative" in kinds or not kinds:
        reasons.append("narrative_only_evidence")

    explicit_non_poolable = [row for row in original_rows if row.get("poolable") is False]
    if explicit_non_poolable:
        notes = sorted({str(r.get("incomparability_reason", "marked non-poolable by protocol")) for r in explicit_non_poolable})
        reasons.append(f"explicitly_marked_non_poolable ({'; '.join(notes)})")

    if len(original_studies) < 2:
        reasons.append(f"fewer_than_two_independent_original_studies (k={len(original_studies)})")

    study_row_counts = defaultdict(list)
    for row in original_rows:
        study_row_counts[row["origin_study"]].append(row["id"])
    multi_row_studies = {s: rids for s, rids in study_row_counts.items() if len(rids) > 1}
    if multi_row_studies:
        detail = ", ".join(f"{s}({len(rids)})" for s, rids in sorted(multi_row_studies.items()))
        reasons.append(f"non_independent_multiple_rows_per_study ({detail})")

    # Check alignment of intervention/comparator and optional comparability dimensions
    pair_keys = {
        (row.get("intervention", "").strip().lower(), row.get("comparator", "").strip().lower())
        for row in original_rows
        if row.get("intervention") or row.get("comparator")
    }
    if len(pair_keys) > 1:
        reasons.append(f"mismatched_intervention_or_comparator ({len(pair_keys)} distinct pairs)")

    for dim in ("scale", "subgroup", "population", "timepoint"):
        vals = {str(row[dim]).strip().lower() for row in original_rows if row.get(dim) not in (None, "")}
        if len(vals) > 1:
            reasons.append(f"mixed_{dim} ({', '.join(sorted(vals))})")

    extracted = []
    measures = set()
    missing_var_ids = []
    for row in original_rows:
        if row.get("kind", "numeric") == "narrative":
            continue
        y, v, measure, src = extract_effect_and_variance(row)
        measures.add(measure)
        if y is None or v is None:
            missing_var_ids.append(row["id"])
        else:
            extracted.append((row["id"], row["origin_study"], y, v))

    if len(measures) > 1:
        reasons.append(f"mixed_effect_measures ({', '.join(sorted(measures))})")
    if missing_var_ids and "narrative_only_evidence" not in reasons:
        reasons.append(f"missing_variance_or_se ({', '.join(missing_var_ids)})")

    # Build descriptive summary for narrative synthesis regardless of pooling eligibility
    numeric_diffs = []
    for row in original_rows:
        kind = row.get("kind", "numeric")
        if kind == "numeric":
            numeric_diffs.append(float(row["intervention_value"]) - float(row["comparator_value"]))
        elif kind == "effect_size":
            numeric_diffs.append(float(row["effect_size"]))

    narrative_summary = {
        "total_extractions": len(rows),
        "original_extractions": len(original_rows),
        "reused_extractions_excluded_from_pooling": reused_ids,
        "independent_original_studies": len(original_studies),
    }
    if numeric_diffs:
        narrative_summary["effect_range"] = {
            "min": round(min(numeric_diffs), 6),
            "max": round(max(numeric_diffs), 6),
            "negative_count": sum(1 for d in numeric_diffs if d < 0),
            "zero_count": sum(1 for d in numeric_diffs if d == 0),
            "positive_count": sum(1 for d in numeric_diffs if d > 0),
        }

    group_obj = {
        "outcome": outcome,
        "metric": metric,
        "design": design,
        "unit": unit,
        "evidence_ids": ids,
        "origin_studies": origins,
        "original_studies": original_studies,
        "pooling_eligible": not reasons,
        "incomparability_reasons": reasons,
        "narrative_summary": narrative_summary,
    }

    if not reasons and len(extracted) >= 2:
        pooled = dersimonian_laird(extracted)
        pooled["effect_measure"] = next(iter(measures))
        group_obj["pooled_estimate"] = pooled
        if pooled["heterogeneity"]["I2_pct"] >= 75.0:
            group_obj["aggregation"] = "meta_analysis_dl_high_heterogeneity"
            group_obj["heterogeneity_warning"] = (
                "Considerable heterogeneity (I2 >= 75%): interpret pooled random-effects estimate with caution "
                "and prioritize subgroup/narrative explanation."
            )
        else:
            group_obj["aggregation"] = "meta_analysis_dl"
    else:
        group_obj["aggregation"] = "descriptive_only"
        group_obj["pooled_estimate"] = None
    return group_obj


# ---------------------------------------------------------------------------
# Protocol, Screening, PRISMA-2020 Conservation Audit, Extraction & Summaries
# ---------------------------------------------------------------------------


def protocol_index(protocol):
    written(protocol, "version", "question", "scope", "stop_rule")
    rules = index(protocol["rules"])
    for rule in rules.values():
        written(rule, "reason")
        insist(
            rule["stage"] in {"title", "full"}
            and rule["decision"] in {"retain", "include", "exclude", "pending"},
            f'Invalid eligibility rule {rule["id"]}',
        )
    queries = index(protocol["searches"])
    for query in queries.values():
        written(query, "database", "date", "query", "filters", "status")
    quality = protocol["quality_dimensions"]
    insist(
        isinstance(quality, list) and quality and all(isinstance(k, str) and k.strip() for k in quality),
        "Quality dimensions must be a nonempty array of labels",
    )
    insist(len(quality) == len(set(quality)), "Duplicate quality dimension")
    return rules, queries


def _audit_dual_reviews(item, stage, rules, allowed):
    """Optionally validate dual-reviewer decisions and return (pair_or_none, disagreed_bool)."""
    reviews = item.get("reviews")
    if not reviews:
        return None, False
    insist(isinstance(reviews, list) and len(reviews) >= 2, f"{stage} reviews must list >=2 reviewers")
    decisions = []
    seen_reviewers = set()
    for rev in reviews:
        written(rev, "reviewer", "decision", "rule_id", "reason")
        insist(rev["reviewer"] not in seen_reviewers, f"Duplicate reviewer {rev['reviewer']}")
        seen_reviewers.add(rev["reviewer"])
        rule = rules.get(rev["rule_id"])
        insist(
            rule and rule["stage"] == stage and rule["decision"] == rev["decision"] and rev["decision"] in allowed,
            f"Reviewer decision disagrees with frozen protocol: {rev}",
        )
        decisions.append(rev["decision"])
    disagreed = len(set(decisions)) > 1
    if disagreed:
        has_adjudication = bool(
            (isinstance(item.get("adjudicator"), str) and item["adjudicator"].strip())
            or (isinstance(item.get("adjudication_note"), str) and item["adjudication_note"].strip())
        )
        insist(has_adjudication, f"Dual-screening disagreement at {stage} requires adjudicator or adjudication_note")
    return (decisions[0], decisions[1]), disagreed


def require_decision(item, stage, rules, allowed):
    written(item, "decision", "rule_id", "reason", "reviewer", "locator")
    rule = rules.get(item["rule_id"])
    insist(
        rule and rule["stage"] == stage and rule["decision"] == item["decision"] and item["decision"] in allowed,
        f"Decision disagrees with frozen protocol: {item}",
    )
    return _audit_dual_reviews(item, stage, rules, allowed)


def screening(packet, rules, queries):
    records = index(packet["records"])
    reports = index(packet["reports"])
    by_report = defaultdict(list)
    flow = defaultdict(list)
    dual_stats = {
        "title": {"pairs": [], "disagreement_report_ids": []},
        "full": {"pairs": [], "disagreement_report_ids": []},
    }
    for record_id, row in records.items():
        written(row, "report_id", "search_id", "title", "version", "url")
        insist(row["report_id"] in reports and row["search_id"] in queries, f"{record_id} lost provenance")
        by_report[row["report_id"]].append(record_id)
        flow["retrieved_records"].append(record_id)
        if duplicate := row.get("duplicate_of"):
            insist(duplicate in records and duplicate != record_id, f"{record_id} duplicate target missing")
            original = records[duplicate]
            insist(
                (original["report_id"], original["version"]) == (row["report_id"], row["version"])
                and not original.get("duplicate_of"),
                f"{record_id} duplicate target must be same version",
            )
            flow["duplicate_records"].append(record_id)

    for report_id, report in reports.items():
        written(report, "study_id", "primary_record", "label")
        primary = report["primary_record"]
        insist(
            primary in by_report[report_id] and not records[primary].get("duplicate_of"),
            f"{report_id} primary record must be one of its distinct versions",
        )
        flow["reports_screened"].append(report_id)
        for record_id in by_report[report_id]:
            if record_id != primary and not records[record_id].get("duplicate_of"):
                flow["alternate_version_records"].append(record_id)
        title = report["title_screen"]
        t_pair, t_dis = require_decision(title, "title", rules, {"retain", "exclude", "pending"})
        if t_pair is not None:
            dual_stats["title"]["pairs"].append(t_pair)
            if t_dis:
                dual_stats["title"]["disagreement_report_ids"].append(report_id)
        full = report.get("full_screen")
        if title["decision"] != "retain":
            insist(full is None, f"{report_id} full screening after title exclusion/pending")
            flow["title_excluded_reports" if title["decision"] == "exclude" else "title_pending_reports"].append(report_id)
            continue
        flow["full_reports_sought"].append(report_id)
        insist(full is not None, f"{report_id} needs explicit full-text status")
        f_pair, f_dis = require_decision(full, "full", rules, {"include", "exclude", "pending"})
        if f_pair is not None:
            dual_stats["full"]["pairs"].append(f_pair)
            if f_dis:
                dual_stats["full"]["disagreement_report_ids"].append(report_id)
        access = full["access"]
        insist(access in {"read", "partial", "unavailable", "not_fetched"}, f"{report_id} access invalid")
        insist(
            access == "read" or full["decision"] == "pending",
            f"{report_id} only verified full text can resolve eligibility",
        )
        if access == "read":
            flow["full_reports_read"].append(report_id)
        flow[{"include": "included_reports", "exclude": "full_excluded_reports", "pending": "full_pending_reports"}[full["decision"]]].append(report_id)
    return records, reports, flow, dual_stats


def verify_prisma_conservation(reports, flow, dual_stats):
    """Verify strict PRISMA-2020 conservation equations and build audit summary."""
    identified = len(flow["retrieved_records"])
    dups = len(flow["duplicate_records"])
    alt_versions = len(flow["alternate_version_records"])
    records_after_dedup = identified - dups
    screened = len(flow["reports_screened"])
    insist(
        records_after_dedup - alt_versions == screened,
        f"PRISMA conservation failed: identified({identified}) - duplicates({dups}) - alt_versions({alt_versions}) != screened({screened})",
    )

    excl_tiab = len(flow["title_excluded_reports"])
    pend_tiab = len(flow["title_pending_reports"])
    sought = len(flow["full_reports_sought"])
    insist(
        screened - excl_tiab - pend_tiab == sought,
        f"PRISMA conservation failed: screened({screened}) - title_excl({excl_tiab}) - title_pend({pend_tiab}) != sought({sought})",
    )

    not_retrieved_ids = [
        rid for rid in flow["full_reports_sought"]
        if reports[rid]["full_screen"]["access"] in {"unavailable", "not_fetched"}
    ]
    partial_access_ids = [
        rid for rid in flow["full_reports_sought"]
        if reports[rid]["full_screen"]["access"] == "partial"
    ]
    assessed = len(flow["full_reports_read"])
    insist(
        sought - len(not_retrieved_ids) - len(partial_access_ids) == assessed,
        f"PRISMA conservation failed: sought({sought}) - not_retrieved({len(not_retrieved_ids)}) - partial({len(partial_access_ids)}) != assessed({assessed})",
    )

    excl_full = len(flow["full_excluded_reports"])
    pend_after_read_ids = [
        rid for rid in flow["full_pending_reports"]
        if reports[rid]["full_screen"]["access"] == "read"
    ]
    incl_reports = len(flow["included_reports"])
    insist(
        assessed - excl_full - len(pend_after_read_ids) == incl_reports,
        f"PRISMA conservation failed: assessed({assessed}) - full_excl({excl_full}) - full_pend_read({len(pend_after_read_ids)}) != included_reports({incl_reports})",
    )

    insist(
        len(flow["full_pending_reports"]) == len(not_retrieved_ids) + len(partial_access_ids) + len(pend_after_read_ids),
        "PRISMA conservation failed: full_pending_reports breakdown mismatch",
    )

    incl_studies = len(flow["included_studies"])
    insist(
        incl_studies <= incl_reports,
        f"PRISMA conservation failed: included_studies({incl_studies}) > included_reports({incl_reports})",
    )

    # Disjointness: pending MUST remain strictly distinct from excluded and included
    pending_set = set(flow["title_pending_reports"]) | set(flow["full_pending_reports"])
    excluded_set = set(flow["title_excluded_reports"]) | set(flow["full_excluded_reports"])
    included_set = set(flow["included_reports"])
    insist(pending_set.isdisjoint(excluded_set), "PRISMA conservation failed: pending overlaps excluded")
    insist(pending_set.isdisjoint(included_set), "PRISMA conservation failed: pending overlaps included")
    insist(excluded_set.isdisjoint(included_set), "PRISMA conservation failed: excluded overlaps included")

    # Full-text exclusion reasons ledger
    excl_reasons = defaultdict(list)
    for rid in flow["full_excluded_reports"]:
        fs = reports[rid]["full_screen"]
        excl_reasons[(fs["rule_id"], fs["reason"])].append(rid)
    excluded_fulltext_by_reason = [
        {"rule_id": rule_id, "reason": reason, "count": len(rids), "report_ids": rids}
        for (rule_id, reason), rids in sorted(excl_reasons.items())
    ]
    insist(
        sum(item["count"] for item in excluded_fulltext_by_reason) == excl_full,
        "PRISMA conservation failed: exclusion reason counts do not sum to full_excluded_reports",
    )

    # Study-to-reports mapping for included studies
    study_to_reports = defaultdict(list)
    for rid in flow["included_reports"]:
        study_to_reports[reports[rid]["study_id"]].append(rid)

    # Dual screening summary
    dual_summary = {}
    for stage in ("title", "full"):
        pairs = dual_stats[stage]["pairs"]
        po, kappa = cohen_kappa(pairs)
        dual_summary[stage] = {
            "dual_screened_count": len(pairs),
            "agreement_rate": po,
            "cohen_kappa": kappa,
            "disagreement_count": len(dual_stats[stage]["disagreement_report_ids"]),
            "disagreement_report_ids": dual_stats[stage]["disagreement_report_ids"],
        }

    return {
        "conservation_passed": True,
        "counts": {
            "identified_records": identified,
            "duplicates_removed": dups,
            "records_after_dedup": records_after_dedup,
            "alternate_versions_linked": alt_versions,
            "screened_reports": screened,
            "excluded_title_abstract": excl_tiab,
            "pending_title_abstract": pend_tiab,
            "sought_for_retrieval": sought,
            "not_retrieved": len(not_retrieved_ids),
            "partially_retrieved": len(partial_access_ids),
            "assessed_fulltext": assessed,
            "excluded_fulltext": excl_full,
            "pending_fulltext_after_read": len(pend_after_read_ids),
            "pending_total": len(pending_set),
            "included_reports": incl_reports,
            "included_studies": incl_studies,
        },
        "pending_by_access": {
            "title_pending": flow["title_pending_reports"],
            "not_retrieved": not_retrieved_ids,
            "partial_access": partial_access_ids,
            "read_but_pending": pend_after_read_ids,
        },
        "excluded_fulltext_by_reason": excluded_fulltext_by_reason,
        "study_to_reports": dict(sorted(study_to_reports.items())),
        "dual_screening": dual_summary,
    }


def extract(packet, records, reports, flow):
    evidence = index(packet["evidence"])
    quality = {report_id: [] for report_id in flow["included_reports"]}
    for row in packet["quality"]:
        written(row, "report_id", "dimension", "judgment", "record_id", "location", "rationale")
        report_id = row["report_id"]
        insist(
            report_id in quality
            and row["record_id"] in records
            and records[row["record_id"]]["report_id"] == report_id,
            "Quality judgment provenance invalid",
        )
        insist(row["judgment"] in {"met", "concern", "unclear"}, "Invalid quality judgment")
        quality[report_id].append(row)
    dimensions = packet["protocol"]["quality_dimensions"]
    for report_id, items in quality.items():
        insist(
            sorted(item["dimension"] for item in items) == sorted(dimensions),
            f"{report_id} missing or repeated quality assessment",
        )

    groups = defaultdict(list)
    observed_reports = set()
    for key, row in evidence.items():
        written(
            row, "report_id", "record_id", "origin_study", "outcome", "metric", "design",
            "unit", "conditions", "location", "origin_type",
        )
        report = reports.get(row["report_id"])
        record = records.get(row["record_id"])
        insist(
            report
            and row["report_id"] in quality
            and record
            and record["report_id"] == row["report_id"]
            and not record.get("duplicate_of"),
            f"{key} evidence is not from an included report version",
        )
        origin_type = row["origin_type"]
        insist(origin_type in {"original", "reused"}, f"{key} invalid origin type")
        if origin_type == "original":
            insist(row["origin_study"] == report["study_id"], f"{key} origin disagrees with report")
        else:
            written(row, "original_locator")
        kind = row.get("kind", "numeric")
        if kind == "numeric":
            written(row, "intervention", "comparator")
            for field in ("intervention_value", "comparator_value"):
                value = row[field]
                insist(_finite_number(value), f"{key} invalid {field}")
        elif kind == "effect_size":
            insist("effect_size" in row and _finite_number(row["effect_size"]), f"{key} invalid effect_size")
        else:
            insist(kind == "narrative", f"{key} invalid evidence kind")
            written(row, "observation")
        groups[(row["outcome"], row["metric"], row["design"], row["unit"])].append(key)
        observed_reports.add(row["report_id"])
    insist(observed_reports == set(quality), "Each included report must contribute an eligible extraction")
    synthesis = [
        evaluate_synthesis_group(outcome, metric, design, unit, ids, evidence)
        for (outcome, metric, design, unit), ids in sorted(groups.items())
    ]
    return evidence, quality, synthesis


def check_summaries(packet, evidence):
    summaries = index(packet["summaries"])
    for key, row in summaries.items():
        written(row, "scope", "finding", "kind")
        insist(row["kind"] in {"supported", "inference", "uncertain", "conflict"}, f"{key} invalid summary kind")
        refs = row["evidence_ids"]
        insist(
            isinstance(refs, list) and len(refs) == len(set(refs)) and all(ref in evidence for ref in refs),
            f"{key} unknown or repeated evidence",
        )
        insist(refs or row["kind"] == "uncertain", f"{key} missing evidence")
        if row["kind"] == "conflict":
            insist(
                len({(evidence[ref]["outcome"], evidence[ref]["metric"], evidence[ref]["design"], evidence[ref]["unit"]) for ref in refs}) == 1
                and len({evidence[ref]["origin_study"] for ref in refs}) >= 2,
                f"{key} conflict requires comparable groups and independent studies",
            )
    return list(summaries.values())


def assemble(packet):
    written(packet, "case_id", "status")
    insist(packet["status"] in {"completed", "partial", "missing_material", "failed"}, "Invalid run status")
    rules, queries = protocol_index(packet["protocol"])
    records, reports, flow, dual_stats = screening(packet, rules, queries)
    evidence, quality, synthesis = extract(packet, records, reports, flow)
    summaries = check_summaries(packet, evidence)
    if flow["full_pending_reports"] or flow["title_pending_reports"]:
        insist(packet["status"] != "completed", "Pending screening needs an honest partial status")
    uncertainty = packet["uncertainty"]
    written(uncertainty, "coverage", "bias", "gaps")
    flow["included_studies"] = sorted({reports[k]["study_id"] for k in flow["included_reports"]})
    prisma_audit = verify_prisma_conservation(reports, flow, dual_stats)
    paths = (
        "retrieved_records", "duplicate_records", "alternate_version_records", "reports_screened",
        "title_excluded_reports", "title_pending_reports", "full_reports_sought", "full_reports_read",
        "full_excluded_reports", "full_pending_reports", "included_reports", "included_studies",
    )
    return {
        "case_id": packet["case_id"],
        "status": packet["status"],
        "protocol": packet["protocol"],
        "flow": {key: {"count": len(flow[key]), "ids": flow[key]} for key in paths},
        "prisma_audit": prisma_audit,
        "records": records,
        "reports": reports,
        "quality": quality,
        "evidence_matrix": evidence,
        "synthesis_groups": synthesis,
        "main_result": summaries,
        "uncertainty": uncertainty,
        "change_records": packet.get("change_records", []),
    }


# ---------------------------------------------------------------------------
# Publication-grade Markdown Renderer
# ---------------------------------------------------------------------------


def _md_escape(text):
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def _overall_rob(rows):
    judgments = [r["judgment"] for r in rows]
    if "concern" in judgments:
        return "Some concerns / High risk"
    if "unclear" in judgments:
        return "Unclear / Partial info"
    return "Low risk / All met"


def render(result):
    proto = result["protocol"]
    audit = result.get("prisma_audit", {})
    counts = audit.get("counts", {})
    lines = [
        f'# 系统性文献综述 · {result["case_id"]}',
        "",
        f'- **研究问题**：{proto["question"]}',
        f'- **协议版本**：`v{proto["version"]}` · **运行状态**：`{result["status"]}`',
        f'- **PRISMA-2020 守恒校验**：`{"PASS" if audit.get("conservation_passed") else "N/A"}`',
    ]

    if pico := proto.get("pico"):
        lines.extend(["", "### 问题拆解 (PICO / PECO)", "", "| 要素 | 定义 |", "| --- | --- |"])
        for k, v in pico.items():
            lines.append(f"| {_md_escape(k)} | {_md_escape(v)} |")

    lines.extend(["", "## 1. 核心证据结论（含证据回链）", ""])
    if result["main_result"]:
        lines.extend(["| ID | 范围 | 判定类别 | 结论 | 支撑证据 ID |", "| --- | --- | --- | --- | --- |"])
        for row in result["main_result"]:
            refs = ", ".join(row["evidence_ids"]) if row["evidence_ids"] else "—"
            lines.append(
                f'| {row["id"]} | {_md_escape(row["scope"])} | `{row["kind"]}` | '
                f'{_md_escape(row["finding"])} | {refs} |'
            )

    lines.extend(["", "## 2. 检索范围与检索溯源", "", f'- **纳入范围**：{proto["scope"]}', f'- **停止条件**：{proto["stop_rule"]}', ""])
    if proto["searches"]:
        lines.extend(["| 检索 ID | 数据库/来源 | 日期 | 检索式 | 限制/过滤条件 | 状态 |", "| --- | --- | --- | --- | --- | --- |"])
        for row in proto["searches"]:
            lines.append(
                f'| {row["id"]} | {_md_escape(row["database"])} | {_md_escape(row["date"])} | '
                f'`{_md_escape(row["query"])}` | {_md_escape(row["filters"])} | `{row["status"]}` |'
            )

    lines.extend(["", "## 3. PRISMA-2020 筛选流转表", ""])
    lines.extend(["| PRISMA 阶段 | 数量 | 组成 ID |", "| --- | ---: | --- |"])
    stage_labels = [
        ("retrieved_records", "检索识别总题录 (Identified records)"),
        ("duplicate_records", "去除精确重复题录 (Exact duplicates removed)"),
        ("alternate_version_records", "归并同报告其他版本 (Alternate versions linked)"),
        ("reports_screened", "进入题录筛选报告 (Reports screened)"),
        ("title_excluded_reports", "题录阶段排除 (Excluded at title/abstract)"),
        ("title_pending_reports", "题录阶段待判 (Pending at title/abstract)"),
        ("full_reports_sought", "寻求全文评估 (Sought for retrieval)"),
        ("full_reports_read", "已获全文并评估 (Assessed for eligibility)"),
        ("full_excluded_reports", "全文阶段排除 (Excluded at full-text)"),
        ("full_pending_reports", "全文阶段待判/未获全文 (Pending / not retrieved)"),
        ("included_reports", "最终纳入报告 (Included reports)"),
        ("included_studies", "最终纳入独立研究 (Included unique studies)"),
    ]
    for key, label in stage_labels:
        row = result["flow"][key]
        ids = ", ".join(row["ids"]) if row["ids"] else "—"
        lines.append(f'| {label} | {row["count"]} | {ids} |')

    if counts:
        lines.extend([
            "",
            f'> 守恒校验：`identified({counts["identified_records"]}) - duplicates({counts["duplicates_removed"]}) '
            f'- alt_versions({counts["alternate_versions_linked"]}) = screened({counts["screened_reports"]})`；'
            f'`screened({counts["screened_reports"]}) - title_excl({counts["excluded_title_abstract"]}) '
            f'- title_pend({counts["pending_title_abstract"]}) = sought({counts["sought_for_retrieval"]})`；'
            f'`sought({counts["sought_for_retrieval"]}) - not_retrieved({counts["not_retrieved"]}) '
            f'- partial({counts["partially_retrieved"]}) = assessed({counts["assessed_fulltext"]})`；'
            f'`assessed({counts["assessed_fulltext"]}) - full_excl({counts["excluded_fulltext"]}) '
            f'- full_pend_read({counts["pending_fulltext_after_read"]}) = included_reports({counts["included_reports"]})`；'
            f'`included_studies({counts["included_studies"]}) <= included_reports({counts["included_reports"]})`。',
        ])

    if excl_reasons := audit.get("excluded_fulltext_by_reason"):
        lines.extend(["", "### 全文排除理由汇总", "", "| 规则 ID | 排除理由 | 数量 | 报告 ID |", "| --- | --- | ---: | --- |"])
        for item in excl_reasons:
            lines.append(
                f'| {item["rule_id"]} | {_md_escape(item["reason"])} | {item["count"]} | {", ".join(item["report_ids"])} |'
            )

    dual = audit.get("dual_screening", {})
    if any(dual.get(s, {}).get("dual_screened_count", 0) > 0 for s in ("title", "full")):
        lines.extend(["", "### 双人筛选一致性与分歧标记", "", "| 阶段 | 双审数 | 一致率 | Cohen's kappa | 分歧数 | 分歧报告 ID |", "| --- | ---: | ---: | ---: | ---: | --- |"])
        for stage in ("title", "full"):
            d = dual[stage]
            if d["dual_screened_count"] > 0:
                dis_ids = ", ".join(d["disagreement_report_ids"]) if d["disagreement_report_ids"] else "—"
                lines.append(
                    f'| {stage} | {d["dual_screened_count"]} | {d["agreement_rate"]} | {d["cohen_kappa"]} | '
                    f'{d["disagreement_count"]} | {dis_ids} |'
                )

    lines.extend(["", "## 4. 纳入研究特征与逐报告筛选记录", ""])
    if result["reports"]:
        lines.extend(["| 报告 ID | 研究 ID | 标签 | 主记录/版本 | 题录判定 | 全文判定与定位 | 原文链接 |", "| --- | --- | --- | --- | --- | --- | --- |"])
        for item in result["reports"].values():
            rec = result["records"][item["primary_record"]]
            ts = item["title_screen"]
            t_txt = f'`{ts["decision"]}` ({ts["rule_id"]}) {_md_escape(ts["reason"])}'
            if fs := item.get("full_screen"):
                f_txt = f'`{fs["decision"]}` ({fs["rule_id"]}, `{fs["access"]}`) {_md_escape(fs["reason"])} @ {_md_escape(fs["locator"])}'
            else:
                f_txt = "—"
            lines.append(
                f'| {item["id"]} | {item["study_id"]} | {_md_escape(item["label"])} | '
                f'{rec["id"]} ({_md_escape(rec["version"])}) | {t_txt} | {f_txt} | [原文]({rec["url"]}) |'
            )

    lines.extend(["", "## 5. 质量评价 / 偏倚风险矩阵 (RoB)", ""])
    dims = proto["quality_dimensions"]
    if result["quality"]:
        header = "| 报告 ID | " + " | ".join(_md_escape(d) for d in dims) + " | 总体评价 |"
        sep = "| --- | " + " | ".join("---" for _ in dims) + " | --- |"
        lines.extend([header, sep])
        for report_id, rows in result["quality"].items():
            by_dim = {r["dimension"]: r for r in rows}
            cells = [f'`{by_dim[d]["judgment"]}` ({_md_escape(by_dim[d]["location"])})' for d in dims]
            lines.append(f'| {report_id} | ' + " | ".join(cells) + f' | {_overall_rob(rows)} |')
        lines.extend(["", "### 质量评价逐条依据与定位", ""])
        for report_id, rows in result["quality"].items():
            for row in rows:
                lines.append(
                    f'- **{report_id}** · `{row["dimension"]}` · `{row["judgment"]}` · '
                    f'{row["rationale"]}（定位：`{row["location"]}`，记录 `{row["record_id"]}`）'
                )

    lines.extend(["", "## 6. 证据综合（可比性门控）", ""])
    for group in result["synthesis_groups"]:
        lines.extend([
            f'### {group["outcome"]} · {group["metric"]} · {group["design"]}（单位：`{group["unit"]}`）',
            "",
            f'- **综合模式**：`{group["aggregation"]}` · **独立原始研究数**：{len(group["original_studies"])} '
            f'（研究：{", ".join(group["original_studies"]) or "—"}）',
        ])
        if group.get("pooled_estimate"):
            pe = group["pooled_estimate"]
            fe, re_est, het = pe["fixed_effect"], pe["random_effects_dl"], pe["heterogeneity"]
            lines.extend([
                f'- **效应量定义**：`{pe["effect_measure"]}`（$k={pe["k_studies"]}$ 项独立研究）',
                "",
                "| 模型 | 合并效应 | SE | 95% CI | Z | p 值 |",
                "| --- | ---: | ---: | --- | ---: | ---: |",
                f'| Fixed-Effect (IV) | {fe["estimate"]} | {fe["se"]} | [{fe["ci_low"]}, {fe["ci_high"]}] | {fe["z"]} | {fe["p_value"]} |',
                f'| Random-Effects (DerSimonian-Laird) | {re_est["estimate"]} | {re_est["se"]} | [{re_est["ci_low"]}, {re_est["ci_high"]}] | {re_est["z"]} | {re_est["p_value"]} |',
                "",
                f'- **异质性检验**：$Q = {het["Q"]}$ ($df={het["df"]}$, $p_Q={het["p_Q"]}$)，$I^2 = {het["I2_pct"]}\\%$，$\\tau^2 = {het["tau2"]}$（`{het["level"]}`）',
            ])
            if warn := group.get("heterogeneity_warning"):
                lines.append(f'- **高异质性警示**：{warn}')
        else:
            reasons_txt = "；".join(group.get("incomparability_reasons", [])) or "未满足定量合并门控"
            lines.append(f'- **不予定量合并原因（叙述综合）**：{reasons_txt}')

        lines.extend(["", "| 证据 ID | 来源研究 / 类型 | 数值或观察 | 实验条件 | 原文定位 | 链接 |", "| --- | --- | --- | --- | --- | --- |"])
        for ref in group["evidence_ids"]:
            row = result["evidence_matrix"][ref]
            rec = result["records"][row["record_id"]]
            kind = row.get("kind", "numeric")
            if kind == "numeric":
                obs = f'{row["intervention"]}={row["intervention_value"]} vs {row["comparator"]}={row["comparator_value"]} {row["unit"]}'
            elif kind == "effect_size":
                obs = f'effect={row["effect_size"]}' + (f' (SE={row["se"]})' if row.get("se") else "")
            else:
                obs = row["observation"]
            orig_tag = f'{row["origin_study"]} (`{row["origin_type"]}`)'
            if row["origin_type"] == "reused":
                orig_tag += f' ← {_md_escape(row["original_locator"])}'
            lines.append(
                f'| {ref} | {orig_tag} | {_md_escape(obs)} | {_md_escape(row["conditions"])} | '
                f'{_md_escape(row["location"])} | [原文]({rec["url"]}) |'
            )
        lines.append("")

    lines.extend(["## 7. 边界限制、偏倚与研究空白", ""])
    for key, note in result["uncertainty"].items():
        lines.append(f'- **{key}**：{note}')

    if result["change_records"]:
        lines.extend(["", "## 8. 协议与判定变更记录", ""])
        for change in result["change_records"]:
            context = " · ".join(
                f"{k}={change[k]}"
                for k in ("version", "report_id", "previous", "current", "locator")
                if k in change
            )
            lines.append(f'- {context} · {change["reason"]}' if context else f'- {change["reason"]}')
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Bibliographic Ingestion & Two-Layer Deduplication (ingest-dedup)
# ---------------------------------------------------------------------------


def normalize_text(text):
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_doi(raw):
    if not raw:
        return ""
    match = DOI_RE.search(str(raw).strip())
    if not match:
        return ""
    return match.group(1).lower().rstrip("./;,")


def normalize_pmid(raw):
    if not raw:
        return ""
    text = re.sub(r"^(?:pmid|pubmed)\s*[:#]?\s*", "", str(raw).strip(), flags=re.I)
    match = re.search(r"\b(\d{5,10})\b", text)
    return match.group(1) if match else ""


def extract_arxiv(raw_arxiv="", url="", version="", doi="", venue="", notes=""):
    for candidate in (raw_arxiv, doi, url, version, venue, notes):
        if not candidate:
            continue
        match = ARXIV_PREFIX_RE.search(str(candidate))
        if match:
            return match.group(1).lower(), (match.group(2) or "").lower()
    if raw_arxiv:
        match = ARXIV_BARE_RE.search(str(raw_arxiv))
        if match:
            return match.group(1).lower(), (match.group(2) or "").lower()
    return "", ""


def extract_first_author_surname(authors):
    if not authors:
        return ""
    if isinstance(authors, list):
        first = str(authors[0]) if authors else ""
    else:
        raw = str(authors).strip()
        parts = re.split(r"\s+and\s+|;", raw, maxsplit=1, flags=re.I)
        first = parts[0].strip()
    if not first:
        return ""
    if "," in first:
        surname = first.split(",", 1)[0]
    else:
        tokens = [t for t in re.split(r"\s+", first) if t]
        surname = tokens[-1] if tokens else ""
    return normalize_text(surname)


def extract_year(raw):
    if raw is None:
        return ""
    match = YEAR_RE.search(str(raw))
    return match.group(1) if match else ""


def classify_report(title, venue, doi, arxiv_base, report_type, version):
    title_str = str(title or "").strip()
    rtype_l = str(report_type or "").lower()
    if ERRATUM_RE.match(title_str) or any(w in rtype_l for w in ("erratum", "corrigendum", "correction", "retraction")):
        return "erratum", True
    venue_l = str(venue or "").lower()
    ver_l = str(version or "").lower()
    is_preprint_doi = doi.startswith("10.48550/arxiv.") or doi.startswith("10.1101/")
    has_preprint_hint = any(h in venue_l or h in ver_l or h in rtype_l for h in PREPRINT_HINTS) or is_preprint_doi
    has_published_venue = bool(venue_l.strip()) and not any(h in venue_l for h in PREPRINT_HINTS)
    if has_published_venue and not is_preprint_doi:
        return "published", False
    if has_preprint_hint or (arxiv_base and not has_published_venue):
        return "preprint", False
    if doi or has_published_venue:
        return "published", False
    return "unknown", False


def _token_jaccard(a, b):
    sa, sb = set(a.split()), set(b.split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _first_nonempty(mapping, *keys):
    for k in keys:
        v = mapping.get(k)
        if v is not None and str(v).strip():
            return str(v).strip()
    return ""


def _parse_csv_tsv(path, delimiter):
    rows = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=delimiter)
        for idx, raw in enumerate(reader, 1):
            norm = {str(k).strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in raw.items() if k is not None}
            rows.append(_canonicalize_raw_entry(norm, path.name, idx))
    return rows


def _parse_json_jsonl(path, is_jsonl):
    text = path.read_text(encoding="utf-8-sig")
    if is_jsonl:
        items = [json.loads(line) for line in text.splitlines() if line.strip()]
    else:
        data = json.loads(text)
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            items = data.get("records") or data.get("items") or data.get("entries") or []
        else:
            raise ValueError(f"Unsupported JSON structure in {path.name}")
    rows = []
    for idx, raw in enumerate(items, 1):
        insist(isinstance(raw, dict), f"JSON entry #{idx} in {path.name} is not an object")
        norm = {str(k).strip().lower(): v for k, v in raw.items()}
        rows.append(_canonicalize_raw_entry(norm, path.name, idx))
    return rows


def _strip_bibtex_braces(val):
    cleaned = re.sub(r"[{}]", "", val)
    return re.sub(r"\s+", " ", cleaned).strip()


def _parse_bibtex(path):
    text = path.read_text(encoding="utf-8-sig")
    rows = []
    i = 0
    n = len(text)
    idx = 0
    while i < n:
        at = text.find("@", i)
        if at == -1:
            break
        m = re.match(r"@([a-zA-Z]+)\s*[{(]", text[at:])
        if not m:
            i = at + 1
            continue
        entry_type = m.group(1).lower()
        open_pos = at + m.end() - 1
        open_ch = text[open_pos]
        close_ch = "}" if open_ch == "{" else ")"
        depth = 0
        j = open_pos
        while j < n:
            ch = text[j]
            if ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0:
                    break
            j += 1
        body = text[open_pos + 1:j]
        i = j + 1
        if entry_type in {"comment", "preamble", "string"}:
            continue
        comma = body.find(",")
        if comma == -1:
            continue
        citekey = body[:comma].strip()
        fields_str = body[comma + 1:]
        fields = {"id": citekey, "report_type": entry_type}
        p = 0
        m_len = len(fields_str)
        while p < m_len:
            while p < m_len and fields_str[p] in " \t\r\n,":
                p += 1
            if p >= m_len:
                break
            eq = fields_str.find("=", p)
            if eq == -1:
                break
            fname = fields_str[p:eq].strip().lower()
            p = eq + 1
            while p < m_len and fields_str[p] in " \t\r\n":
                p += 1
            if p >= m_len:
                break
            if fields_str[p] == "{":
                d = 0
                start = p + 1
                while p < m_len:
                    if fields_str[p] == "{":
                        d += 1
                    elif fields_str[p] == "}":
                        d -= 1
                        if d == 0:
                            break
                    p += 1
                fval = _strip_bibtex_braces(fields_str[start:p])
                p += 1
            elif fields_str[p] == '"':
                start = p + 1
                p += 1
                while p < m_len and fields_str[p] != '"':
                    if fields_str[p] == "\\" and p + 1 < m_len:
                        p += 2
                        continue
                    p += 1
                fval = _strip_bibtex_braces(fields_str[start:p])
                p += 1
            else:
                start = p
                while p < m_len and fields_str[p] not in ",\r\n":
                    p += 1
                fval = fields_str[start:p].strip()
            if fname:
                fields[fname] = fval
        idx += 1
        rows.append(_canonicalize_raw_entry(fields, path.name, idx))
    return rows


def _parse_ris(path):
    text = path.read_text(encoding="utf-8-sig")
    rows = []
    cur = defaultdict(list)
    last_tag = None
    idx = 0
    tag_re = re.compile(r"^([A-Z0-9]{2})\s{1,2}-\s?(.*)$")

    def flush():
        nonlocal idx
        if not cur:
            return
        idx += 1
        flat = {
            "report_type": "; ".join(cur.get("TY", [])),
            "id": "; ".join(cur.get("ID", []) or cur.get("AN", [])),
            "title": " ".join(cur.get("TI", []) or cur.get("T1", []) or cur.get("CT", [])),
            "authors": "; ".join(cur.get("AU", []) or cur.get("A1", [])),
            "year": "; ".join(cur.get("PY", []) or cur.get("Y1", []) or cur.get("DA", [])),
            "doi": "; ".join(cur.get("DO", []) or cur.get("DI", [])),
            "pmid": "; ".join(cur.get("PM", []) or cur.get("AN", [])),
            "venue": "; ".join(cur.get("JO", []) or cur.get("JF", []) or cur.get("T2", []) or cur.get("JA", [])),
            "url": "; ".join(cur.get("UR", []) or cur.get("L1", [])),
            "abstract": " ".join(cur.get("AB", []) or cur.get("N2", [])),
            "notes": "; ".join(cur.get("N1", []) or cur.get("M1", [])),
            "database": "; ".join(cur.get("DB", [])),
        }
        rows.append(_canonicalize_raw_entry(flat, path.name, idx))
        cur.clear()

    for line in text.splitlines():
        m = tag_re.match(line)
        if m:
            tag, val = m.group(1), m.group(2).strip()
            if tag == "ER":
                flush()
                last_tag = None
            else:
                cur[tag].append(val)
                last_tag = tag
        elif last_tag and line.strip():
            cur[last_tag][-1] = f"{cur[last_tag][-1]} {line.strip()}".strip()
    flush()
    return rows


def _canonicalize_raw_entry(norm, source_file, row_index):
    src_id = _first_nonempty(norm, "id", "record_id", "source_record_id", "source_id", "uid", "citekey", "key")
    if not src_id:
        src_id = f"{Path(source_file).stem}:{row_index}"
    title = _first_nonempty(norm, "title", "ti", "article_title", "document_title")
    authors = norm.get("authors") or norm.get("author") or norm.get("au") or norm.get("creator") or ""
    if isinstance(authors, list):
        authors_str = "; ".join(str(a) for a in authors)
    else:
        authors_str = str(authors).strip()
    year = extract_year(_first_nonempty(norm, "year", "py", "pub_year", "publication_year", "date"))
    doi = normalize_doi(_first_nonempty(norm, "doi", "di"))
    pmid = normalize_pmid(_first_nonempty(norm, "pmid", "pubmed_id", "pm"))
    raw_arxiv = _first_nonempty(norm, "arxiv", "arxiv_id", "eprint", "preprint_id")
    venue = _first_nonempty(norm, "venue", "journal", "booktitle", "publication", "source_title", "jo")
    url = _first_nonempty(norm, "url", "link", "uri", "pdf_url")
    version = _first_nonempty(norm, "version", "ver", "edition")
    database = _first_nonempty(norm, "database", "search_id", "source", "db", "source_db") or Path(source_file).stem
    report_type = _first_nonempty(norm, "report_type", "type", "pub_type", "document_type")
    abstract = _first_nonempty(norm, "abstract", "ab")
    notes = _first_nonempty(norm, "notes", "note", "comments")
    explicit_study = _first_nonempty(norm, "study_id", "trial_registration", "trial_id", "nct")

    arxiv_base, arxiv_ver = extract_arxiv(raw_arxiv, url, version, doi, venue, notes)
    arxiv_full = f"{arxiv_base}{arxiv_ver}" if arxiv_base else ""
    if not version:
        version = f"arXiv:{arxiv_full}" if arxiv_full else (f"DOI:{doi}" if doi else (venue or report_type or "unspecified"))

    report_class, is_erratum = classify_report(title, venue, doi, arxiv_base, report_type, version)
    norm_title = normalize_text(title)
    core_title = normalize_text(ERRATUM_RE.sub("", title))
    first_author = extract_first_author_surname(authors_str)
    trial_ids = sorted({m.upper() for m in TRIAL_ID_RE.findall(" ".join([title, abstract, notes, explicit_study]))})

    return {
        "source_file": source_file,
        "source_record_id": src_id,
        "database": database,
        "title": title,
        "authors": authors_str,
        "first_author_surname": first_author,
        "year": year,
        "venue": venue,
        "version": version,
        "url": url,
        "report_type": report_type,
        "report_class": report_class,
        "is_erratum": is_erratum,
        "identifiers": {
            "doi": doi,
            "pmid": pmid,
            "arxiv_base": arxiv_base,
            "arxiv_version": arxiv_ver,
            "arxiv_full": arxiv_full,
            "trial_ids": trial_ids,
        },
        "norm_title": norm_title,
        "core_title": core_title,
    }


def load_bibliographic_file(path, fmt="auto"):
    ext = path.suffix.lower() if fmt == "auto" else f".{fmt.lower().lstrip('.')}"
    if ext == ".csv":
        return _parse_csv_tsv(path, ",")
    if ext == ".tsv":
        return _parse_csv_tsv(path, "\t")
    if ext == ".json":
        return _parse_json_jsonl(path, False)
    if ext == ".jsonl":
        return _parse_json_jsonl(path, True)
    if ext in {".bib", ".bibtex"}:
        return _parse_bibtex(path)
    if ext == ".ris":
        return _parse_ris(path)
    raise ValueError(f"Unsupported bibliographic format for {path.name}: {ext}")


def ingest_and_deduplicate(raw_entries):
    """Deterministically separate exact duplicates vs alternate versions vs multiple reports of the same study."""
    records = []
    canonical_non_dups = []
    seen_ids = set()

    for idx, entry in enumerate(raw_entries, 1):
        rec = dict(entry)
        cid = rec["source_record_id"]
        if cid in seen_ids:
            cid = f"{cid}#{idx}"
        seen_ids.add(cid)
        rec["canonical_record_id"] = cid
        rec["duplicate_of"] = None
        rec["match_basis"] = None
        rec["relation_to_primary"] = "primary_report"
        rec["linked_to_record_id"] = None

        ids = rec["identifiers"]
        # Layer 1: Exact duplicate detection (same bibliographic artifact & version)
        dup_target = None
        dup_basis = None
        for prev in canonical_non_dups:
            pids = prev["identifiers"]
            same_class = prev["report_class"] == rec["report_class"]
            if ids["doi"] and pids["doi"] and ids["doi"] == pids["doi"] and prev["is_erratum"] == rec["is_erratum"]:
                if not (ids["arxiv_base"] and pids["arxiv_base"] and ids["arxiv_version"] != pids["arxiv_version"]):
                    dup_target, dup_basis = prev, "exact_doi"
                    break
            if ids["pmid"] and pids["pmid"] and ids["pmid"] == pids["pmid"] and prev["is_erratum"] == rec["is_erratum"]:
                dup_target, dup_basis = prev, "exact_pmid"
                break
            if ids["arxiv_base"] and pids["arxiv_base"] and ids["arxiv_base"] == pids["arxiv_base"]:
                if ids["arxiv_version"] == pids["arxiv_version"] and same_class:
                    dup_target, dup_basis = prev, "exact_arxiv_version"
                    break
            if (
                rec["norm_title"]
                and prev["norm_title"] == rec["norm_title"]
                and rec["first_author_surname"]
                and prev["first_author_surname"] == rec["first_author_surname"]
                and rec["year"]
                and prev["year"] == rec["year"]
                and same_class
            ):
                # Do not collapse distinct versions or distinct non-empty DOIs/PMIDs as exact duplicates
                doi_conflict = bool(ids["doi"] and pids["doi"] and ids["doi"] != pids["doi"])
                pmid_conflict = bool(ids["pmid"] and pids["pmid"] and ids["pmid"] != pids["pmid"])
                ver_conflict = bool(ids["arxiv_base"] and pids["arxiv_base"] and ids["arxiv_version"] != pids["arxiv_version"])
                if not (doi_conflict or pmid_conflict or ver_conflict):
                    dup_target, dup_basis = prev, "exact_title_author_year"
                    break

        if dup_target is not None:
            rec["duplicate_of"] = dup_target["canonical_record_id"]
            rec["match_basis"] = dup_basis
            rec["relation_to_primary"] = "exact_duplicate"
            rec["linked_to_record_id"] = dup_target["canonical_record_id"]
            rec["report_id"] = dup_target["report_id"]
            rec["study_id"] = dup_target["study_id"]
            records.append(rec)
            continue

        # Layer 2: Same-study linkage (prioritize exact arXiv version linkage > trial ID > erratum > title+author)
        linked = None
        rel = None
        same_report = False

        # Pass 2a: Same arXiv base ID (prefer matching another preprint as alternate version of same report)
        if ids["arxiv_base"]:
            preprint_match = next(
                (p for p in canonical_non_dups if p["identifiers"]["arxiv_base"] == ids["arxiv_base"] and p["report_class"] == "preprint"),
                None,
            )
            any_arxiv_match = preprint_match or next(
                (p for p in canonical_non_dups if p["identifiers"]["arxiv_base"] == ids["arxiv_base"]),
                None,
            )
            if any_arxiv_match is not None:
                linked = any_arxiv_match
                if linked["report_class"] == "preprint" and rec["report_class"] == "preprint":
                    rel, same_report = "alternate_version_same_report", True
                else:
                    rel, same_report = "same_study_preprint_published_pair", False

        # Pass 2b: Shared trial registration ID (NCT/ISRCTN/etc.)
        if linked is None and ids["trial_ids"]:
            for prev in canonical_non_dups:
                shared_trials = set(ids["trial_ids"]) & set(prev["identifiers"]["trial_ids"])
                if shared_trials:
                    linked, rel, same_report = prev, f"same_study_shared_trial_id:{sorted(shared_trials)[0]}", False
                    break

        # Pass 2c: Erratum / corrigendum / correction linked to main paper
        if linked is None and rec["core_title"]:
            for prev in canonical_non_dups:
                if (rec["is_erratum"] != prev["is_erratum"]) and prev["core_title"]:
                    sim = _token_jaccard(rec["core_title"], prev["core_title"])
                    same_auth = (
                        not rec["first_author_surname"]
                        or not prev["first_author_surname"]
                        or rec["first_author_surname"] == prev["first_author_surname"]
                    )
                    if sim >= 0.8 and same_auth:
                        linked, rel, same_report = prev, "same_study_erratum_or_correction", False
                        break

        # Pass 2d: Preprint + journal/conference pair or cross-year multi-report of same study
        if linked is None and rec["core_title"] and rec["first_author_surname"]:
            for prev in canonical_non_dups:
                if prev["core_title"] and prev["first_author_surname"] == rec["first_author_surname"]:
                    sim = _token_jaccard(rec["core_title"], prev["core_title"])
                    if sim >= 0.85:
                        if {rec["report_class"], prev["report_class"]} == {"preprint", "published"}:
                            linked, rel, same_report = prev, "same_study_preprint_published_pair", False
                        else:
                            linked, rel, same_report = prev, "same_study_multiple_reports", False
                        break

        if linked is not None:
            rec["study_id"] = linked["study_id"]
            rec["linked_to_record_id"] = linked["canonical_record_id"]
            rec["relation_to_primary"] = rel
            rec["report_id"] = linked["report_id"] if same_report else f"REP-{len({r['report_id'] for r in canonical_non_dups}) + 1:04d}"
        else:
            study_num = len({r["study_id"] for r in canonical_non_dups}) + 1
            rep_num = len({r["report_id"] for r in canonical_non_dups}) + 1
            rec["study_id"] = f"STU-{study_num:04d}"
            rec["report_id"] = f"REP-{rep_num:04d}"

        canonical_non_dups.append(rec)
        records.append(rec)

    study_clusters = defaultdict(lambda: {"reports": [], "records": [], "exact_duplicates": [], "alternate_versions": []})
    for rec in records:
        cl = study_clusters[rec["study_id"]]
        if rec["report_id"] not in cl["reports"]:
            cl["reports"].append(rec["report_id"])
        cl["records"].append(rec["canonical_record_id"])
        if rec["duplicate_of"]:
            cl["exact_duplicates"].append(rec["canonical_record_id"])
        elif rec["relation_to_primary"] == "alternate_version_same_report":
            cl["alternate_versions"].append(rec["canonical_record_id"])

    exact_dups = [r for r in records if r["duplicate_of"]]
    alt_vers = [r for r in records if r["relation_to_primary"] == "alternate_version_same_report"]
    multi_report_studies = {sid: info for sid, info in study_clusters.items() if len(info["reports"]) > 1}
    distinct_reports = sorted({r["report_id"] for r in records})

    return {
        "summary": {
            "raw_records": len(records),
            "exact_duplicates_removed": len(exact_dups),
            "unique_records_after_dedup": len(records) - len(exact_dups),
            "alternate_version_records": len(alt_vers),
            "distinct_reports": len(distinct_reports),
            "study_clusters": len(study_clusters),
            "multi_report_studies": len(multi_report_studies),
        },
        "records": records,
        "study_clusters": dict(sorted(study_clusters.items())),
        "multi_report_study_clusters": dict(sorted(multi_report_studies.items())),
    }


def render_dedup_markdown(dedup_result):
    s = dedup_result["summary"]
    lines = [
        "# 题录去重与同研究多报告归并日志",
        "",
        "| 指标 | 数量 |",
        "| --- | ---: |",
        f'| 原始导入题录 (raw_records) | {s["raw_records"]} |',
        f'| 精确重复题录 (exact_duplicates_removed) | {s["exact_duplicates_removed"]} |',
        f'| 去重后唯一题录 (unique_records_after_dedup) | {s["unique_records_after_dedup"]} |',
        f'| 同报告其他版本 (alternate_version_records) | {s["alternate_version_records"]} |',
        f'| 独立待筛报告 (distinct_reports) | {s["distinct_reports"]} |',
        f'| 独立研究聚类 (study_clusters) | {s["study_clusters"]} |',
        f'| 含多报告的研究数 (multi_report_studies) | {s["multi_report_studies"]} |',
        "",
        "## 逐条归并明细",
        "",
        "| 规范 ID | 源记录 ID | 源文件 | 报告 ID | 研究 ID | 类别 | 关系/匹配依据 | 重复/关联指向 | 题名 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in dedup_result["records"]:
        basis = r["match_basis"] or r["relation_to_primary"]
        target = r["duplicate_of"] or r["linked_to_record_id"] or "—"
        lines.append(
            f'| {r["canonical_record_id"]} | {_md_escape(r["source_record_id"])} | {_md_escape(r["source_file"])} | '
            f'{r["report_id"]} | {r["study_id"]} | `{r["report_class"]}` | `{basis}` | {target} | {_md_escape(r["title"])} |'
        )
    if dedup_result["multi_report_study_clusters"]:
        lines.extend(["", "## 同研究多报告关联（预印本/期刊/勘误/同注册号）", ""])
        for sid, info in dedup_result["multi_report_study_clusters"].items():
            lines.append(f'- **{sid}**：报告 `{", ".join(info["reports"])}` · 题录 `{", ".join(info["records"])}`')
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# CLI Entrypoint (100% backwards-compatible with `review.py ledger.json --out`)
# ---------------------------------------------------------------------------


def _run_replay(packet_path, out_dir):
    packet = json.loads(packet_path.read_text(encoding="utf-8-sig"))
    result = assemble(packet)
    report = render(result)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "review.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "review.md").write_text(report, encoding="utf-8")
    return result


def _run_ingest_dedup(input_paths, out_dir, fmt):
    all_entries = []
    for path in input_paths:
        all_entries.extend(load_bibliographic_file(path, fmt=fmt))
    dedup = ingest_and_deduplicate(all_entries)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "dedup_log.json").write_text(json.dumps(dedup, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "dedup_log.md").write_text(render_dedup_markdown(dedup), encoding="utf-8")
    return dedup


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in {"replay", "ingest-dedup"}:
        parser = argparse.ArgumentParser(description=__doc__)
        sub = parser.add_subparsers(dest="command", required=True)

        p_replay = sub.add_parser("replay", help="Replay and audit a systematic review ledger JSON.")
        p_replay.add_argument("packet", type=Path)
        p_replay.add_argument("--out", type=Path, required=True)

        p_dedup = sub.add_parser(
            "ingest-dedup",
            help="Ingest CSV/TSV/JSON/JSONL/BibTeX/RIS files and separate exact duplicates from multi-report studies.",
        )
        p_dedup.add_argument("inputs", nargs="+", type=Path)
        p_dedup.add_argument("--out", type=Path, required=True)
        p_dedup.add_argument("--format", default="auto", choices=["auto", "csv", "tsv", "json", "jsonl", "bib", "ris"])

        args = parser.parse_args(argv)
        try:
            if args.command == "replay":
                _run_replay(args.packet, args.out)
            else:
                _run_ingest_dedup(args.inputs, args.out, args.format)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            parser.exit(1, f"Invalid review: {error}\n")
        return

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        _run_replay(args.packet, args.out)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f"Invalid review: {error}\n")


if __name__ == "__main__":
    main()

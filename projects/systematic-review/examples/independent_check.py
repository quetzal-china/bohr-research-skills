"""Cross-check the replay using relational queries over the source ledger."""

import sqlite3
from contextlib import closing


FLOW_SQL = {
    "retrieved_records": "SELECT id FROM input_records",
    "duplicate_records": "SELECT id FROM input_records WHERE duplicate_id IS NOT NULL",
    "alternate_version_records": """SELECT r.id FROM input_records r JOIN assessments a
        ON a.id = r.report_id WHERE a.primary_record != r.id AND duplicate_id IS NULL""",
    "reports_screened": "SELECT id FROM assessments",
    "title_excluded_reports": "SELECT id FROM assessments WHERE title_decision = 'exclude'",
    "title_pending_reports": "SELECT id FROM assessments WHERE title_decision = 'pending'",
    "full_reports_sought": "SELECT id FROM assessments WHERE title_decision = 'retain'",
    "full_reports_read": "SELECT id FROM assessments WHERE access = 'read'",
    "full_excluded_reports": "SELECT id FROM assessments WHERE full_decision = 'exclude'",
    "full_pending_reports": "SELECT id FROM assessments WHERE full_decision = 'pending'",
    "included_reports": "SELECT id FROM assessments WHERE full_decision = 'include'",
    "included_studies": "SELECT DISTINCT study_id FROM assessments WHERE full_decision = 'include'",
}


def verify(packet, output):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE input_records(id, report_id, duplicate_id);
            CREATE TABLE assessments(id, primary_record, study_id, title_decision, full_decision, access);
            CREATE TABLE findings(id, outcome, metric, design, unit, origin, origin_type);
        """)
        db.executemany("INSERT INTO input_records VALUES (?,?,?)", [
            (r["id"], r["report_id"], r.get("duplicate_of")) for r in packet["records"]
        ])
        db.executemany("INSERT INTO assessments VALUES (?,?,?,?,?,?)", [
            (r["id"], r["primary_record"], r["study_id"], r["title_screen"]["decision"],
             r.get("full_screen", {}).get("decision"), r.get("full_screen", {}).get("access"))
            for r in packet["reports"]
        ])
        db.executemany("INSERT INTO findings VALUES (?,?,?,?,?,?,?)", [
            (r["id"], r["outcome"], r["metric"], r["design"], r["unit"], r["origin_study"], r["origin_type"])
            for r in packet["evidence"]
        ])
        for field, query in FLOW_SQL.items():
            ids = sorted(row[0] for row in db.execute(query))
            expected = output["flow"][field]
            if ids != sorted(expected["ids"]) or len(ids) != expected["count"]:
                raise ValueError(f"Independent flow check disagrees: {field}")
        sql_groups = {}
        query = """SELECT outcome, metric, design, unit, GROUP_CONCAT(id),
                   GROUP_CONCAT(DISTINCT origin),
                   GROUP_CONCAT(DISTINCT CASE WHEN origin_type='original' THEN origin END)
                   FROM findings GROUP BY outcome, metric, design, unit"""
        for outcome, metric, design, unit, ids, origins, original in db.execute(query):
            sql_groups[outcome, metric, design, unit] = (
                set(ids.split(",")), set(origins.split(",")), set(original.split(",")) if original else set()
            )
        program_groups = {
            (row["outcome"], row["metric"], row["design"], row["unit"]):
                (set(row["evidence_ids"]), set(row["origin_studies"]), set(row["original_studies"]))
            for row in output["synthesis_groups"]
        }
        if sql_groups != program_groups:
            raise ValueError("Independent grouping disagrees")
        return {"flow_checks": len(FLOW_SQL), "groups_checked": len(sql_groups),
                "rows_if_mistaken_for_studies": len(packet["evidence"]),
                "included_studies": output["flow"]["included_studies"]["count"]}

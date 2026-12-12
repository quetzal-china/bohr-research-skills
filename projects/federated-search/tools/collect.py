"""Collect one small metadata page per source for offline replay."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


MAX_BYTES = 1_000_000
TIMEOUT = 15


def requests_for(query, limit):
    crossref = urlencode({
        "query.bibliographic": query,
        "rows": limit,
        "select": "DOI,title,author,published,issued,container-title,type,URL",
    })
    europepmc = urlencode({
        "query": query, "format": "json", "resultType": "lite", "pageSize": limit,
    })
    return {
        "crossref": "https://api.crossref.org/works?" + crossref,
        "europepmc": "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + europepmc,
    }


def collect_page(source, url, output_dir, limit):
    report = {
        "id": f"{source}-1", "source": source, "request": url,
        "requested_at": datetime.now(timezone.utc).isoformat(), "page_limit": limit,
    }
    request = Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "BohrFederatedLiteratureReplay/1.0",
    })
    try:
        with urlopen(request, timeout=TIMEOUT) as response:
            report["http_status"] = response.status
            report["response_url"] = response.geturl()
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError(f"Response exceeded {MAX_BYTES} bytes")
        payload = json.loads(raw)
        if source == "crossref":
            rows = payload["message"]["items"]
            hits = payload["message"].get("total-results")
        else:
            rows = payload["resultList"]["result"]
            hits = payload.get("hitCount")
        if not isinstance(rows, list) or len(rows) > limit:
            raise ValueError("Response does not contain the requested bounded result list")
    except HTTPError as error:
        report.update(status="unavailable", http_status=error.code, detail=f"HTTP {error.code}: {error.reason}")
        retry = error.headers.get("Retry-After") if error.headers else None
        if retry is not None:
            report["retry_after"] = retry
        error.close()
    except (URLError, TimeoutError, ValueError, KeyError, TypeError, AttributeError, OSError) as error:
        report.update(status="unavailable", detail=str(error))
    else:
        snapshot = f"{source}-1.json"
        (output_dir / snapshot).write_bytes(raw)
        omitted = not isinstance(hits, int) or hits != len(rows)
        report.update(path=snapshot, response_rows=len(rows), reported_hits=hits, complete=not omitted)
        if omitted:
            report["scope_detail"] = "First response page only; further matching records may exist."
    report["captured_at"] = datetime.now(timezone.utc).isoformat()
    return report


def collect(query, limit, output_dir):
    output_dir.mkdir(parents=True, exist_ok=False)
    queries = [
        collect_page(source, url, output_dir, limit)
        for source, url in requests_for(query, limit).items()
    ]
    manifest = {
        "case_id": f"live-metadata-{output_dir.name}",
        "question": query,
        "queries": queries,
    }
    path = output_dir / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path, queries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="A non-sensitive scholarly search term or phrase sent to both services")
    parser.add_argument("--limit", type=int, default=5, choices=range(1, 11), metavar="1-10")
    parser.add_argument("--out-dir", required=True, type=Path, help="A new directory for the manifest and responses")
    args = parser.parse_args()
    query = args.query.strip()
    if not query or len(query) > 300:
        parser.error("query must contain 1 to 300 characters")
    try:
        path, queries = collect(query, args.limit, args.out_dir)
    except OSError as error:
        parser.exit(2, f"Could not save collection: {error}\n")
    for report in queries:
        description = report.get("detail") or f"{report['response_rows']} retained metadata rows"
        print(f"{report['source']}: {description}")
    print(path)
    return int(all(report.get("status") == "unavailable" for report in queries))


if __name__ == "__main__":
    raise SystemExit(main())

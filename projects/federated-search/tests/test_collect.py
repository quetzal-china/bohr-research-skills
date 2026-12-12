import io
import json
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "skill" / "scripts"))

import collect
from replay import replay


class Response(io.BytesIO):
    status = 200

    def geturl(self):
        return "https://api.crossref.org/works"


def test_collection_records_retained_page_and_rate_limited_source(tmp_path, monkeypatch):
    raw = json.dumps({"message": {
        "items": [{"DOI": "10.1234/a", "title": ["Example"]}],
        "total-results": 8,
    }}).encode()
    requests = []

    def open_url(request, timeout):
        requests.append(request.full_url)
        assert timeout == collect.TIMEOUT
        if urlsplit(request.full_url).netloc == "api.crossref.org":
            return Response(raw)
        raise HTTPError(request.full_url, 429, "Too Many Requests", {"Retry-After": "60"}, None)

    monkeypatch.setattr(collect, "urlopen", open_url)
    output = tmp_path / "search"
    manifest, reports = collect.collect("open access 中文", 1, output)
    assert len(requests) == 2
    assert parse_qs(urlsplit(requests[0]).query)["query.bibliographic"] == ["open access 中文"]
    assert parse_qs(urlsplit(requests[1]).query)["query"] == ["open access 中文"]
    assert (output / reports[0]["path"]).read_bytes() == raw
    assert reports[0]["complete"] is False
    assert reports[1]["retry_after"] == "60"
    result = replay(manifest)
    assert result["status"] == "partial"
    assert result["coverage"]["input_rows"] == 1
    assert [query["outcome"] for query in result["query_log"]] == ["partial_snapshot", "unavailable"]

"""Refresh the offline evidence browser from the public demo outputs."""

import json
import re
from pathlib import Path

from independent_check import verify


ROOT = Path(__file__).resolve().parent


def main():
    demo = ROOT.parent / "demo-output"
    ledger = json.loads((demo / "ledger.json").read_text(encoding="utf-8"))
    result = json.loads((demo / "review.json").read_text(encoding="utf-8"))
    if result["case_id"] != "darcy-fno-bounded-2026-12" or result["case_id"] != ledger["case_id"]:
        raise ValueError("Only the public Darcy demo may be embedded in the distributed page.")
    check = verify(ledger, result)
    payload = json.dumps(result, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    page = ROOT / "flow.html"
    pattern = r'(<script type="application/json" id="snapshot">).*?(</script>)'
    updated, count = re.subn(pattern, lambda match: match[1] + payload + match[2],
                             page.read_text(encoding="utf-8"), flags=re.DOTALL)
    if count != 1:
        raise ValueError("Expected a single snapshot element.")
    page.write_text(updated, encoding="utf-8", newline="\n")
    print(json.dumps(check))


if __name__ == "__main__":
    main()

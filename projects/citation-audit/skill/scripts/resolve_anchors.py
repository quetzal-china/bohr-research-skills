"""Check whether evidence anchors resolve in the designated review materials."""
import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path


def normalize(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def read_anchor(ref, root, cache):
    name, excerpt = ref["file"], normalize(ref["quote"])
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not excerpt:
        raise ValueError("anchor requires a non-empty quote and a file under the material root")
    if path not in cache:
        raw = path.read_bytes()
        cache[path] = raw.decode("utf-8-sig"), hashlib.sha256(raw).hexdigest()
    original, digest = cache[path]
    text = normalize(original)
    positions = [match.start() for match in re.finditer(f"(?={re.escape(excerpt)})", text)]
    return {
        "file": name, "quote": ref["quote"], "location": ref.get("location"),
        "url": ref.get("url"),
        "snapshot_sha256": digest, "matches": len(positions),
        "normalized_offsets": positions,
        "state": {0: "absent", 1: "unique"}.get(len(positions), "ambiguous"),
    }


def audit(rows, root):
    root = Path(root).resolve()
    cache = {}
    output = []
    seen = set()
    for row in rows:
        key = row["id"]
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError(f"empty or repeated review item id: {key!r}")
        seen.add(key)
        evidence = []
        for role in ("claim", "source"):
            for ref in row.get(role, []):
                try:
                    item = read_anchor(ref, root, cache)
                except (OSError, UnicodeError, ValueError, KeyError) as error:
                    item = {"file": ref.get("file"), "state": "unavailable", "reason": str(error)}
                evidence.append(dict(item, role=role))
        roles = {item["role"] for item in evidence}
        all_unique = all(item["state"] == "unique" for item in evidence)
        output.append({
            "id": key,
            "anchors": evidence,
            "anchor_status": "resolved" if roles == {"claim", "source"} and all_unique else "review",
            "missing_roles": sorted({"claim", "source"} - roles),
        })
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        rows = json.loads(args.ledger.read_text(encoding="utf-8-sig"))["rows"]
        payload = {"rows": audit(rows, args.root)}
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
        parser.exit(2, f"Evidence ledger error: {error}\n")
    report = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(report + "\n", encoding="utf-8")
    else:
        print(report)


if __name__ == "__main__":
    main()

"""Offline research replay. The six selected abstracts are a bounded case."""
import argparse
from pathlib import Path
import re
import json
import html
import hashlib
import math
import sys
from tempfile import TemporaryDirectory
import shutil
import subprocess
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skill"))
from inquiry import run


def verify(plan, folder):
    for record in plan["sources"]:
        url = record["url"]
        if not re.fullmatch(r"https://arxiv\.org/abs/[0-9.]+v[0-9]+", url):
            raise ValueError("Unexpected source")
        if folder:
            raw = (folder / (url.split("/")[-1] + ".html")).read_bytes()
        else:
            with urlopen(url, timeout=30) as response:
                raw = response.read()
        text = raw.decode("utf8")
        title = html.unescape(re.search(r'<meta name="citation_title" content="([^"]+)', text)[1])
        block = re.search(r"<blockquote[^>]*>(.*?)</blockquote>", text, re.S)[1]
        abstract = " ".join(html.unescape(re.sub("<[^>]*>", "", block)).split())
        if hashlib.sha256(abstract.encode("utf8")).hexdigest() != record["abstract_sha256"]:
            raise ValueError("Abstract context changed: " + url)
        snapshot = (HERE / record["file"]).read_text(encoding="utf8").splitlines()
        if title != snapshot[0] or any(abstract.count(q) != 1 for q in snapshot[1:]):
            raise ValueError("Source changed or quotation ambiguous: " + url)
    print("Verified six titles and twelve distinct excerpt locations.")


def compute(report):
    # The numeric parser is only for the published example. No automated pooling.
    rows = {}
    for key, expected_size in {"P": 2, "R": 2, "T": 3, "V1": 3, "V2": 4}.items():
        fields = [report["evidence"][key+"."+role] for role in ["number","scope"]]
        if any(link["state"] != "linked" for link in fields):
            continue
        value = fields[0]["quote"].split("=")[-1]
        values = [float(x) for x in re.findall(r"\d+\.\d+", value)]
        if len(values) != expected_size:
            raise ValueError(key)
        rows[key] = dict(center=values[0], components=values[1:], scale=math.hypot(*values[1:]))
    contrasts = {}
    for key in ("R", "T", "V2"):
        if not {key, "P"} <= rows.keys():
            continue
        delta = rows[key]["center"] - rows["P"]["center"]
        salience = delta / math.hypot(rows[key]["scale"], rows["P"]["scale"])
        contrasts[key] = dict(delta=round(delta, 3), nominal_ratio=round(salience, 4))
    checks = [k for k in ("T", "V2") if k in contrasts]
    if "R" not in contrasts:
        status = "baseline_missing"
    elif not checks:
        status = "counterchecks_missing"
    elif any(abs(contrasts[k]["nominal_ratio"]) <= 3 for k in checks):
        status = "counterexample_present"
    else:
        status = "not_established"
    return dict(rows=rows, versus_base=contrasts, baseline_generalization=status,
                assumptions="Illustrative arithmetic on rounded km/s/Mpc inputs. Independent quadrature, no covariance model.",
                scope="Do not pool these estimates. V1 is historical. J is photometry in magnitudes.")


def removal_trial(plan, baseline):
    """Compare a fresh rerun without a version family against the in-memory dependency check."""
    changes = []
    operations = 0
    expected = {
        "Planck": {"pair","generalize"}, "SH0ES": {"pair","generalize"},
        "Freedman":{"generalize"}, "CCHP":{"generalize","revision"}, "JWST":{"scope"}
    }
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for family, truth in expected.items():
            folder = root / family
            folder.mkdir()
            for record in plan["sources"]:
                if record["family"] != family:
                    shutil.copyfile(HERE / record["file"], folder / record["file"])
            # Full rescan from a physically reduced corpus. No previously computed links reused.
            replay = run(plan, folder)
            operations += replay["distinct_term_file_scans"]
            lost = set()
            for original, after in zip(baseline["conclusions"], replay["conclusions"], strict=True):
                names = ("state", "blocked_by", "available_by_group", "missing_groups", "counter_available", "counter_unavailable")
                target = {k: after[k] for k in names}
                if target != {k: original[k] for k in names}:
                    lost.add(original["id"])
                projected = original["sensitive_to"].get("family:"+family,
                                                        {k: original[k] for k in names})
                if projected != target:
                    raise AssertionError(f"Rerun mismatch for {family}, {original['id']}")
            if lost != truth:
                raise AssertionError(f"Unexpected impact of {family}: {lost}")
            remaining = compute(replay)
            changes.append(dict(family=family, affected=sorted(lost),
                                retained_contrasts=sorted(remaining["versus_base"]),
                                generalization=remaining["baseline_generalization"]))
    return dict(comparisons=20, affected=sum(len(c["affected"]) for c in changes),
                additional_term_file_scans={"full_replays":operations, "dependency_projection":0},
                families=changes)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,help="New directory to retain the report")
    source=parser.add_mutually_exclusive_group()
    source.add_argument("--live",action="store_true",help="Check six public arXiv pages")
    source.add_argument("--originals",type=Path,help="Verify cached arXiv HTML pages")
    args=parser.parse_args()
    plan=json.loads((HERE/"plan.json").read_text(encoding="utf8"))
    if args.live or args.originals:
        verify(plan, args.originals)
    with TemporaryDirectory() as temp:
        folder=Path(temp) if args.out is None else args.out
        if args.out:
            folder.mkdir(parents=True,exist_ok=False)
        target=folder/"ledger.json"
        subprocess.run([sys.executable, HERE.parent/"skill"/"inquiry.py", HERE/"plan.json", target],check=True)
        report=json.loads(target.read_text(encoding="utf8"))
        if not all(link["state"]=="linked" for link in report["evidence"].values()):
            raise ValueError("Check excerpt anchors before interpreting the example")
        result=compute(report)
        result["removal_trial"]=removal_trial(plan,report)
        (folder/"evaluation.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
        print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()


"""Compile trusted LaTeX with local tools and verify the actual PDF."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


RERUN = re.compile(r"rerun to get|please \(re\)run|label\(s\) may have changed", re.I)
FATAL = re.compile(r"undefined references|undefined citations|"
                   r"(?:reference|citation).+undefined|multiply defined|"
                   r"missing character:|cannot open font map file|overfull \\[hv]box", re.I)
LABEL = re.compile(r"\\newlabel\{([^{}]+)\}\{\{([^{}]*)\}\{([^{}]*)\}")
CITATION = re.compile(r"\\bibcite\{([^{}]+)\}\{([^{}]+)\}")


def digest(path):
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def normalize(text):
    return " ".join(text.split())


def run(command, cwd, env, log):
    try:
        process = subprocess.run(command, cwd=cwd, env=env, text=True, encoding="utf-8",
                                 errors="replace", stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, timeout=40, check=False)
        status, transcript = process.returncode, process.stdout
    except subprocess.TimeoutExpired as exc:
        status = 124
        transcript = (exc.stdout or b"").decode("utf-8", "replace") + "\nProcess timed out.\n"
    except OSError as exc:
        status, transcript = 127, str(exc)
    log.write_text(transcript, encoding="utf-8")
    return status, transcript


def read_aux(directory, basename):
    pending = [directory / (basename + ".aux")]
    visited, labels, citations = set(), {}, {}
    digest_items = {}
    while pending:
        artifact = pending.pop()
        if artifact in visited or not artifact.is_file():
            continue
        visited.add(artifact)
        digest_items[artifact.relative_to(directory).as_posix()] = digest(artifact)
        contents = artifact.read_text(encoding="utf-8", errors="replace")
        labels.update((key, {"number": number, "page": page})
                      for key, number, page in LABEL.findall(contents))
        citations.update(CITATION.findall(contents))
        for child in re.findall(r"\\@input\{([^{}]+\.aux)\}", contents):
            candidate = (directory / child).resolve()
            if candidate.is_relative_to(directory):
                pending.append(candidate)
    for extension in (".toc", ".lof", ".lot", ".out"):
        artifact = directory / (basename + extension)
        if artifact.is_file():
            digest_items[artifact.name] = digest(artifact)
    return digest_items, labels, citations


def verify(checks, labels, citations, text, pages):
    found = {key: labels.get(key, {}).get("number") == str(value)
             for key, value in checks.get("labels", {}).items()}
    cited = {key: citations.get(key) == str(value)
             for key, value in checks.get("citations", {}).items()}
    text_found = {needle: normalize(needle) in normalize(text)
                  for needle in checks.get("pdf_text", [])}
    page_ok = "pages" not in checks or pages == checks["pages"]
    return {"labels": found, "citations": cited, "pdf_text": text_found, "pages": page_ok}


def validate_checks(checks):
    if not isinstance(checks, dict) or set(checks) - {"labels", "citations", "pdf_text", "pages"}:
        raise ValueError("unknown check field")
    for key in ("labels", "citations"):
        mapping = checks.get(key, {})
        if not isinstance(mapping, dict) or any(not name.strip() or type(value) not in (int, str)
                                                or not str(value).strip()
                                                for name, value in mapping.items()):
            raise ValueError(f"{key} must map identifiers to nonempty numbers or strings")
    needles = checks.get("pdf_text", [])
    if not isinstance(needles, list) or any(not isinstance(item, str) or not item.strip()
                                            for item in needles):
        raise ValueError("pdf_text must be a list of nonempty strings")
    if not (checks.get("labels") or checks.get("citations") or needles):
        raise ValueError("provide at least one explicit label, citation or PDF text check")
    if "pages" in checks and (type(checks["pages"]) is not int or checks["pages"] < 1):
        raise ValueError("pages must be a positive integer")


def recorded_project_inputs(out, project, basename):
    recorder = out / (basename + ".fls")
    files = {}
    if not recorder.is_file():
        return files
    for line in recorder.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.startswith("INPUT "):
            continue
        file = (project / line.removeprefix("INPUT ")).resolve()
        if file.is_relative_to(project) and not file.is_relative_to(out) and file.is_file():
            relative = file.relative_to(project).as_posix()
            if relative not in files:
                files[relative] = digest(file)
    return files


def build(args, checks):
    project, out, basename = args.main.parent, args.out, args.main.stem
    env = os.environ.copy()
    env.update(SOURCE_DATE_EPOCH=str(args.epoch), FORCE_SOURCE_DATE="1", TZ="UTC")
    tools = {"latex": args.engine, "text": "pdftotext", "info": "pdfinfo"}
    if args.render:
        tools["render"] = "pdftoppm"
    versions = {}
    report = {"status": "blocked", "main": args.main.name, "epoch": args.epoch,
              "versions": versions, "runs": [], "diagnostics": []}
    for name, binary in tools.items():
        if shutil.which(binary) is None:
            report["diagnostics"].append(f"missing executable: {binary}")
            return report
        code, version = run([binary, "--version" if name == "latex" else "-v"],
                            project, env, out / (name + "-version.log"))
        if code != 0:
            report["diagnostics"].append(f"could not read tool version: {binary}")
            return report
        versions[name] = version.splitlines()[0] if version.splitlines() else "unknown"
    report["main_sha256"] = digest(args.main)
    command = [args.engine, "-no-shell-escape", "-no-mktex=fmt", "-no-mktex=pk",
               "-halt-on-error", "-interaction=nonstopmode", "-file-line-error",
               "-recorder", f"-output-directory={out}", args.main.name]
    report["command"] = command
    last = None
    stable = False
    for round_no in range(1, args.max_passes + 1):
        stem = f"pass-{round_no}"
        rc, transcript = run(command, project, env, out / (stem + ".stdout.log"))
        log = out / (basename + ".log")
        if log.is_file():
            shutil.copyfile(log, out / (stem + ".tex.log"))
        state, labels, citations = read_aux(out, basename)
        stable = rc == 0 and last == state and not RERUN.search(transcript)
        report["runs"].append({"pass": round_no, "exit_code": rc,
                               "aux_stable": stable, "aux_hashes": state})
        if rc != 0 or stable:
            break
        last = state
    if rc != 0:
        report["status"] = "compile_failed"
        report["diagnostics"] = [line for line in transcript.splitlines()
                                 if re.search(r":[0-9]+:|^!|error|timed out", line, re.I)][-12:]
        return report
    report["project_input_sha256"] = recorded_project_inputs(out, project, basename)
    if not stable:
        report["diagnostics"].append("reference files did not converge within the pass cap")
    warnings = [line for line in transcript.splitlines() if FATAL.search(line)]
    report["diagnostics"].extend(warnings)
    pdf = out / (basename + ".pdf")
    if not pdf.is_file():
        report["status"] = "verification_failed"
        report["diagnostics"].append("compiler did not generate a PDF")
        return report
    textfile = out / (basename + ".txt")
    rc, _ = run(["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), str(textfile)],
                project, env, out / "pdf-text.log")
    info_rc, info = run(["pdfinfo", str(pdf)], project, env, out / "pdf-info.log")
    match = re.search(r"^Pages:\s+(\d+)", info, re.M)
    pages = int(match[1]) if match else None
    text = textfile.read_text(encoding="utf-8") if textfile.is_file() else ""
    report["pdf"] = {"file": pdf.name, "pages": pages, "sha256": digest(pdf)}
    report["labels"], report["citations"] = labels, citations
    verified = verify(checks, labels, citations, text, pages)
    report["checks"] = verified
    if rc != 0 or info_rc != 0 or not pages:
        report["diagnostics"].append("Poppler could not read PDF contents or metadata")
    if not all(all(item.values()) if isinstance(item, dict) else item for item in verified.values()):
        report["diagnostics"].append("one or more explicit reference or PDF checks failed")
    if args.render and pages:
        render_rc, _ = run(["pdftoppm", "-r", "120", "-png", str(pdf), str(out / "page")],
                           project, env, out / "pdf-render.log")
        if render_rc != 0 or len(list(out.glob("page-*.png"))) != pages:
            report["diagnostics"].append("page render incomplete")
    report["status"] = "verification_failed" if report["diagnostics"] else "verified"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("main", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--check", type=Path, required=True)
    parser.add_argument("--engine", choices=("pdflatex", "xelatex", "lualatex"), default="pdflatex")
    parser.add_argument("--epoch", type=int, default=1704067200)
    parser.add_argument("--max-passes", type=int, choices=range(2, 7), default=4)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    try:
        args.main, args.out = args.main.resolve(), args.out.resolve()
        if not args.main.is_file() or args.main.suffix != ".tex" or args.main.name.startswith("-"):
            raise ValueError("explicit main .tex required")
        checks = json.loads(args.check.read_text(encoding="utf-8"))
        validate_checks(checks)
        args.out.mkdir(parents=True)
        report = build(args, checks)
        (args.out / "build-report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(report["status"])
        if report["status"] != "verified":
            raise SystemExit(1)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        parser.exit(2, f"invalid input or output: {exc}\n")


if __name__ == "__main__":
    main()

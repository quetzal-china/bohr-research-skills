# Contributing to Bohr Research Skills

Thank you for contributing to **Bohr Research Skills** (`quetzal-china/bohr-research-skills`). Every project in `projects/<slug>/` is designed as a self-contained, auditable scientific workflow or deterministic plotting suite that can be replayed offline and verified mechanically.

---

## Core Engineering Standards

### 1. Contract-First Design (`skill/SKILL.md`)
- Every project ships an installable skill bundle inside `projects/<slug>/skill/`.
- `SKILL.md` must begin with valid YAML frontmatter containing non-empty `name` and `description` fields, and stay concise (under 120–250 lines per the project's `tools/pack_check.py`).
- Explicitly state scope, required inputs, exact output schemas, and inference boundaries—never claim statistical validity, full-database recall, or domain conclusions beyond what the recorded evidence supports.

### 2. Stdlib-First & Minimal Dependencies
- **Research & audit workflows**: Core scripts and offline demos must run on **Python 3.10+ standard library only** (`pytest` may be used for tests; optional extras like `scipy` or `PyMuPDF` must be clearly gated and documented).
- **Deterministic scientific plotting suites (`s01`–`s06`)**: Restrict third-party dependencies strictly to standard scientific Python packages declared in each project's `tools/pack_check.py` (e.g., `matplotlib`, `numpy`, `scipy`, `pandas`, `Pillow`, `PyMuPDF`, `pypdf`), with zero external binary or proprietary dependencies.

### 3. Lesson #13: Warn-First Auditing
- **Never silently guess or fabricate** missing units, ambiguous identities, disputed titles, or unverified citations.
- When an identity conflict, missing full text, unit mismatch, or out-of-spec figure attribute is encountered, surface it explicitly in structured JSON (`pending_references`, `open_points`, `issues.json`, `preflight.json`) so a human reviewer can inspect the exact source anchor and adjudicate.
- Every calculator and preflight checker must report honest failures on negative/tampered test cases and produce zero false positives on clean inputs.

### 4. Reproducible Testing Without Cache Pollution
Always run tests with bytecode generation and pytest cache disabled so no untracked artifacts pollute `skill/` or project directories:

```bash
PYTHONDONTWRITEBYTECODE=1 python -B -m pytest -p no:cacheprovider -v
```

- All default test suites must pass **100% offline** using deterministic synthetic fixtures or versioned public snapshots with recorded SHA-256 hashes.
- Live network verification (e.g., `--live` against arXiv, Crossref, or R source mirrors) must always be opt-in.

### 5. Packaging & Security Hygiene (`tools/pack_check.py`)
Every project includes `tools/pack_check.py` to enforce bundle hygiene before submission or release:

```bash
python -B tools/pack_check.py
```

Checklist enforced by `pack_check.py`:
- **UTF-8 text only inside `skill/`**: No binary blobs, no NUL bytes, no symlinks, no `__pycache__`, `.pytest_cache`, `.venv`, or `.git` directories.
- **Size & file-count bounds**: `<= 50` files, `<= 500 KB` per file, `<= 2 MB` total per `skill/` bundle.
- **Required metadata**: Valid `SKILL.md` frontmatter, `SUBMISSION.md` with `# 好任务` / `# 好作品` / `# 好效果` sections, and single-line `GITHUB_URL.txt` pointing to the public repository path.
- **Zero secrets or local paths**: Never commit API tokens, credentials, private directories, or host-specific filesystem paths.

---

## Pre-PR Verification Checklist

Before opening a pull request against a project directory:

1. Run the project's demo / CLI entrypoint and inspect the generated artifacts in a temporary output directory (do not commit scratch outputs).
2. Run offline tests cleanly:
   ```bash
   cd projects/<slug>
   PYTHONDONTWRITEBYTECODE=1 python -B -m pytest -p no:cacheprovider -v
   python -B tools/pack_check.py
   ```
3. Verify `git status` and `git diff --stat` contain no `__pycache__`, `.pytest_cache`, temporary outputs, credentials, or unintended edits to other project bundles.
4. Keep documentation, test counts, and metrics strictly grounded in locally verified command outputs.

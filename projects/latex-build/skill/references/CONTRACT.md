# Local TeX verification contract

Use Python 3.10+, a preinstalled TeX Live engine, and Poppler `pdftotext` and `pdfinfo`.
For page images, also use `pdftoppm`.

```sh
python scripts/build.py main.tex work-first --engine pdflatex --check checks.json --render
```

The input is trusted editable TeX with an explicit main file. All relative inputs resolve as the engine normally resolves them from the main file's directory. Use a fresh output directory so previous auxiliaries cannot hide a missing build step. The default epoch is 2024-01-01 UTC; choose a documented case-specific epoch when required.

```json
{
  "labels": {"eq:area": "1"},
  "citations": {"derivation": "1"},
  "pdf_text": ["Equation (1)", "A 5 3 16"],
  "pages": 1
}
```

Each label or citation maps to its expected number. PDF text assertions use whitespace-normalized substring matching against Poppler layout extraction. Include whole rows where possible. Page count is optional. Set at least one content or reference assertion. Citation assertions are designed for ordinary `\bibcite` entries. The verifier does not run BibTeX or Biber or compare every graphic, equation glyph, and link target. Visually inspect math, fit and association on the rendered pages.

The local reports preserve compiler and tool versions, flags, pass logs, auxiliary SHA-256 fingerprints, recorder-listed local input hashes, matched labels and citations, PDF text and hash, and optional PNG images. Use the compiler's log and recorder for package/class/font provenance. The structured report ends in one of four states:

- `verified`: successful build, stable auxiliaries and required readback checks succeeded.
- `blocked`: required local tooling is unavailable.
- `compile_failed`: an engine invocation failed or timed out.
- `verification_failed`: the engine returned success but references failed to settle, strict warnings remained, or PDF/readback/render checks failed.

The script exits 0 for verified, 1 for the other reported runtime states, and 2 for invalid invocation. The case-specific platform result still follows the original contract.

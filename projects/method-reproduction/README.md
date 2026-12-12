# Reproducing numerical methods with certified references

[Open the live tolerance explorer](https://quetzal-china.github.io/bohr-research-skills/projects/method-reproduction/examples/compare.html) to inspect all ten checks. Choose B1 and compare each solver's error with the original tolerance, or open a local comparison report.

This Skill supports [Paper Reproduction and Method Validation](https://play.bohrium.com/challenge/challenge-da62e8d4/guide). It keeps execution status separate from metric agreement and requires comparable inputs, parameter provenance, advance tolerances and a reproducible cause check.

## Run the Longley demonstration

1. Download [NIST's Longley ASCII file](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/DATA/Longley.dat). Preserve bytes. The CLI checks SHA-256 `fc4b0c824f8f0b834eb8e7d1c4c7e0b3cebdd7987bcb085e8f5e1007582480ea`.
2. Run `python examples/demo.py /path/to/Longley.dat --out longley-comparison.json` from this project. The same command works offline once the file is present. It records Python/version, platform, model, the file fingerprint and all comparisons.
3. Run `python -m pytest -q` and `python tools/pack_check.py`. Set `NIST_LONGLEY_PATH` to the downloaded file to include the real-data integration test.

Open [`examples/compare.html`](examples/compare.html) in a browser from a local checkout. It includes the Longley comparison derived from the demonstration and reads the demo JSON or JSON from the metric comparator. The table and plot work offline. The multiplier explores trial bounds while keeping the original report decisions and measured errors visible.

The example uses the same 16 rows, 6 predictors and intercept from [NIST's Longley dataset](https://www.itl.nist.gov/div898/strd/lls/data/Longley.shtml), referencing James W. Longley (1967), *Journal of the American Statistical Association* 62, pp. 819–841. The ten targets and their benchmark values come from [NIST's certification](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/v-Longley.shtml). The comparison tolerance is specified in code before either method runs. It is an example acceptance rule, not an official contest threshold. See [NIST's licensing statement](https://www.nist.gov/open/license). This repository links to the original data and paper citation without republishing either source.

## Observed example

Both solvers completed on the same unscaled design matrix and response in CPython 3.13.17 on Windows x86-64. Normal equations matched **3/10** NIST targets and Householder QR matched **10/10**. Both produced R² of approximately **0.9954790045773**, yet all seven normal-equation coefficients exceeded their predeclared bounds.

| NIST metric | Allowed absolute error | Normal equations error | Householder QR error |
| --- | ---: | ---: | ---: |
| B0 | 3.48e-4 | **1.93e-2** | 1.00e-9 |
| B1 | 1.51e-9 | **4.06e-7** | 6.60e-14 |
| B2 | 4.58e-12 | **5.98e-10** | 6.00e-17 |
| B3 | 2.03e-10 | **8.91e-9** | 5.70e-15 |
| B4 | 1.04e-10 | **2.58e-9** | 5.00e-16 |
| B5 | 6.11e-12 | **2.05e-9** | 4.65e-16 |
| B6 | 1.83e-7 | **9.86e-6** | 3.80e-12 |
| R² | 1.01e-10 | 5.00e-16 | 2.60e-15 |

Bold errors exceed `1e-12 + 1e-10 × abs(NIST certified value)`. These rounded display values come from the `limit` and `absolute_error` fields in the re-run JSON. The other two NIST targets, residual sum of squares and residual standard deviation, also matched for both solvers.

The design matrix, response, parameters and metric calculation were held fixed. Forming the Gram matrix squares the 2-norm condition number, so the normal-equation path can amplify rounding. This experiment does not separate the effects of forming that matrix and solving its system in floating point.

This is one reproducible comparison on a published problem. It does not reconstruct the author's software environment or estimate a baseline Agent's gain on the three official cases. The organizers provide their own cases and required result contract.

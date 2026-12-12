# Reproducing numerical methods with certified references

This Skill supports [Paper Reproduction and Method Validation](https://play.bohrium.com/challenge/challenge-da62e8d4/guide). It keeps execution status separate from metric agreement and requires comparable inputs, parameter provenance, advance tolerances and a reproducible cause check.

## Run the Longley demonstration

1. Download [NIST's Longley ASCII file](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/DATA/Longley.dat). Preserve bytes. The CLI checks SHA-256 `fc4b0c824f8f0b834eb8e7d1c4c7e0b3cebdd7987bcb085e8f5e1007582480ea`.
2. Run `python examples/demo.py /path/to/Longley.dat --out longley-comparison.json` from this project. The same command works offline once the file is present. It records Python/version, platform, model, the file fingerprint and all comparisons.
3. Run `python -m pytest -q` and `python tools/pack_check.py`. Set `NIST_LONGLEY_PATH` to the downloaded file to include the real-data integration test.

The example uses the same 16 rows, 6 predictors and intercept from [NIST's Longley dataset](https://www.itl.nist.gov/div898/strd/lls/data/Longley.shtml), referencing James W. Longley (1967), *Journal of the American Statistical Association* 62, pp. 819–841. The ten targets and their benchmark values come from [NIST's certification](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/v-Longley.shtml). The comparison tolerance is specified in code before either method runs. It is an example acceptance rule, not an official contest threshold. See [NIST's licensing statement](https://www.nist.gov/open/license). This repository links to the original data and paper citation without republishing either source.

## Observed example

Both implementations completed in CPython 3.13.17 on Windows x86-64 using only the standard library. Unscaled normal equations matched 3/10 targets, while unscaled Householder QR matched 10/10. All seven normal-equation coefficients were outside tolerance despite agreement of R², residual sum of squares and residual standard deviation. Because the design matrix, response, parameters and metric calculation were held fixed, this experiment isolates the solver path. Forming the Gram matrix squares the 2-norm condition number, which explains why this solver path can amplify rounding; the experiment does not separately apportion that effect versus the floating-point elimination steps.

This is one reproducible comparison on a published problem. It does not reconstruct the author's software environment or estimate a baseline Agent's gain on the three official cases. The organizers provide their own cases and required result contract.

# SUSI27 Runtime Snapshot

This directory contains the lightweight runtime files needed for independent
verification of Miho's 2027 athletic admissions formula calculations.

Included:

- `susi27_staging.sqlite3`
- `susi27_university_formula_plugins.py`
- `susi27_formula_*.py`
- `test_susi27_formula_*.py`
- `source_files` symlink to the official PDF pack
- `source_texts_clean` symlink to the cleaned text pack
- `texts/` active extraction files used by existing formula tests
- `verify_27_audit/fetched_pdfs/` fetched text files and PDF symlinks

Use this snapshot with the Miho code repo:

```bash
git clone https://github.com/etlab8320/miho-ai.git
git clone https://github.com/etlab8320/korea-susi27-athletic-reference.git

cd miho-ai
export MIHO_SUSI27_STAGING_DB="$(pwd)/../korea-susi27-athletic-reference/runtime/susi27_pipeline/susi27_staging.sqlite3"
```

For direct formula plugin checks:

```bash
cd ../korea-susi27-athletic-reference/runtime/susi27_pipeline
pytest -q test_susi27_formula_knut.py test_susi27_formula_daegu_catholic.py \
  test_susi27_formula_dongmyeong.py test_susi27_formula_kyunghee.py \
  test_susi27_formula_hanbat.py --tb=short
```

The official PDF/TXT source pack lives at the repository root under
`source_files/` and `source_texts_clean/`.

Important verifier note:

- Not every school has a separate `susi27_formula_<school>.py` module.
- 경희대학교 and 동명대학교 are implemented in the integrated runtime file
  `susi27_university_formula_plugins.py` as `@formula("경희대학교")` and
  `@formula("동명대학교")`.
- Do not mark those schools as plugin-missing only because a separate
  `susi27_formula_kyunghee.py` or `susi27_formula_dongmyeong.py` file is absent.

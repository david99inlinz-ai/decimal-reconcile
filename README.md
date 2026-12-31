# Decimal Reconcile

Compare a CSV with a row-level CSV export of its imported table. The tool recalculates a chosen amount column from the original text, joins records on a unique text key, and reports changed, missing and extra records. Two offsetting errors can leave the grand total unchanged; they still appear as individual differences.

## Quick start

Python 3.10+ and the standard library are sufficient. Both files are opened read-only. No database connection or DuckDB installation is required for the auditor.

```sh
python decimal_reconcile.py examples/source.csv examples/imported.csv --key id --column amount
python -m unittest -v test_decimal_reconcile
```

The example exits 1 and identifies key `002`: its amount changed from `0.49` to `0.00`. Row order does not matter. To check another numeric column, run again with its name. Choose a source-system ID that was preserved when importing and exporting. Keep leading zeros in that ID.

## Read the JSON report

`source_total` and `imported_total` are exact fixed-point strings. `imported_minus_source` gives the signed difference. The counts always include every row. `--limit N` bounds the detailed list (default 100); `omitted_details` records how many more differ. A missing row and a row with zero value are distinct. Exit codes are 0 for an exact match, 1 for differences, and 2 for invalid inputs or usage.

Set `--scale N` to the required decimal places (0–36, default 2). Tokens are parsed directly into scaled Python integers. Additional trailing zeros are allowed. Other excess decimal places are rejected before comparison. The tool accepts ordinary signed decimal notation with a leading digit, no thousands separators, and up to 256 characters per token. Exponents, blank amounts and nonfinite values are rejected. There is no binary floating-point arithmetic.

Inputs must be comma-delimited UTF-8 CSVs (optional BOM), with unique headers and a unique nonblank text key per record. Quoted values are supported. Key comparison is case-sensitive and retains surrounding spaces. The auditor keeps both key/amount maps in memory. Its evidence describes the exported values; export formatting can hide differences that are present inside a database. The tool does not alter or rebuild existing imports.

## Why compare with the source?

DeerFlow's [pinned CSV loader](https://github.com/bytedance/deer-flow/blob/86099b02c72fcde62b9181826e1e29a53d681fe7/skills/public/data-analysis/scripts/analyze.py#L426-L432) materializes DuckDB's inferred types. In a synthetic file of 21,000 rows containing `10` followed by `0.49`, DuckDB 1.5.5 inferred `BIGINT`. Running the loader's SQL returned 21,001 rows, a minimum of 0 and a sum of 210000. Closing and reopening the persisted table produced identical results.

[iamnotokaysinceuleft's upstream PR #10143](https://github.com/bytedance/deer-flow/pull/10143) detects late fractions in sampled integer columns and changes the CSV cache generation. At the [tested PR revision](https://github.com/bytedance/deer-flow/commit/b2411e1bb2839e9e7644c8c974ca14893793e5e2), its CSV import functions selected `DOUBLE` for this fixture, returning a minimum of 0.49 and a sum displayed as 210000.49, including after reopening. This verifies materialized-table behavior on the fixture. DeerFlow's complete cache-selection workflow was not executed here. The PR includes separate cache tests. A displayed floating-point total does not establish exact decimal arithmetic.

## Upstream patch and license

The [loader-only patch](patches/deerflow-10143-loader.patch) reproduces the changes to `analyze.py` between the two pinned commits, including the cache marker. Credit for that fix belongs to the upstream PR author. The full PR also includes upstream tests and documentation. The independent reconciliation CLI and its tests were written for this project.

To verify patch applicability in a separate checkout of DeerFlow at `86099b02c72fcde62b9181826e1e29a53d681fe7`, use `git apply --check /path/to/deerflow-10143-loader.patch`. Running the auditor does not apply it. This repository includes the [MIT license and original notices](LICENSE); the [upstream license](https://github.com/bytedance/deer-flow/blob/86099b02c72fcde62b9181826e1e29a53d681fe7/LICENSE) accompanies the loader changes.

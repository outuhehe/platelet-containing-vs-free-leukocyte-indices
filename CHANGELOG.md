# Change log

## DuckDB migration 1.1: dependency declaration fix (2026-12-21)

- Added pillow==13.0.0 and matplotlib==3.11.2 to environment/requirements-analysis.txt and updated the Python prerequisite lines in README, REPRODUCE and environment notes after the clean oxygen-PC reproduction required both packages.

## 1.0-duckdb. DuckDB backend migration (2026-12-21)

- Removed PostgreSQL, DBI, RPostgres, psql, db.env and pgpass requirements. run_platelet_all.py now loads local Parquet or CSV files as in-memory DuckDB views and executes extraction SQL in the same process.
- Split extraction SQL into standalone files for roster queries, codebooks, available-case index, strict five-index panel, eICU panels and panel admissions. R extraction stages now validate local CSV outputs instead of opening database connections.
- Added one-command launchers (run_platelet_all.cmd/.ps1/.sh), run_platelet_config.ini.example, docs/DATA_SETUP.md, environment notes and expected-output verification with 47 aggregate CSV checkpoints.
- Preserved published estimates: numeric formatting of exported ratios follows the original 15-significant-digit representation so paired AUC DeLong comparisons reproduce the frozen values exactly.
- Removed database-only exploratory probes and credentials templates; no published result changed.

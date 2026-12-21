# Reproduction guide (platelet study, DuckDB backend)

## 1. Prerequisites

- Python 3.9+ with duckdb==1.5.5, pillow==13.0.0 and matplotlib==3.11.2: python -m pip install -r environment/requirements-analysis.txt
- R 4.6.1 with data.table, pROC and survRM2. Run Rscript install_pkgs.R once if these packages are missing.
- Local MIMIC-IV v3.1 and eICU-CRD v2.0 files arranged as described in docs/DATA_SETUP.md.
- No PostgreSQL server, psql, port, password or database load step is required.

## 2. Data folder

Accepted layouts are <data-dir>/mimiciv_hosp/<table>.parquet|.csv.gz|.csv, <data-dir>/mimiciv_derived/<table>.parquet|.csv.gz|.csv and <data-dir>/eicu_crd/<table>.parquet|.csv.gz|.csv. Aliases hosp, derived and eicu are accepted. Required tables: mimiciv_hosp.patients, admissions, labevents, diagnoses_icd, procedures_icd, d_icd_procedures; mimiciv_derived.charlson; eicu_crd.patient and lab. The runner checks all nine tables before extraction.

## 3. Configure

Place data at ./data, or copy run_platelet_config.ini.example to run_platelet_config.ini and set [data] dir and optional [executables] rscript. Command-line --data-dir and --rscript override the file; PLATELET_DATA_DIR and RSCRIPT environment variables are also recognized.

## 4. Run

Preflight:

    python run_platelet_all.py --preflight

Fast logic validation (skips the IPW bootstrap; verifies all 45 non-bootstrap outputs and skips the 2 bootstrap CI CSVs):

    python run_platelet_all.py --data-dir /path/to/data --skip-bootstrap --verify

Full published pipeline:

    python run_platelet_all.py --data-dir /path/to/data --verify

Windows: run_platelet_all.cmd or .\run_platelet_all.ps1. macOS/Linux: bash run_platelet_all.sh.

## 5. Stages and options

Stages 01-15 run in order; extraction stages prepare CSV inputs in outputs/interim/ through DuckDB and then call the matching R validator or analysis script. Optional stage 21 runs only with --include-optional. Use --from, --to or --only for targeted reruns. Logs are in outputs/logs/, run summary in outputs/run_summary.json, and verified aggregate outputs are copied to results/.

## 6. Verification

All 47 files in expected_output/ are compared with outputs/tables/ after the run with numeric tolerance 1e-9 and canonical row ordering. Missing files, changed headers, row-count changes or numeric differences above tolerance make the run fail. The expected files include the paper-format Table 2, Table 3 and sensitivity outputs.

## 7. Troubleshooting

- PREFLIGHT fails: verify the nine required tables in docs/DATA_SETUP.md and the selected Python environment.
- R package missing: run Rscript install_pkgs.R and confirm Rscript is on PATH or set rscript in run_platelet_config.ini.
- Numeric assertion failure: rerun only the affected stage with --only <stage>, inspect outputs/logs/<stage>.txt, and confirm outputs/interim/cbc_export_v2.csv came from stage 02 in this same package folder.
- Stage 11 mismatch after manual edits: restore the original outputs/interim/cbc_export_v2.csv from stage 02; do not edit frozen intermediate values.

# Platelet-free vs platelet-containing inflammatory indices and in-hospital mortality after major abdominal surgery (MIMIC-IV v3.1 and eICU-CRD v2.0)

Reproducibility code for the analysis of preoperative complete blood count inflammatory indices and in-hospital mortality among adults undergoing major abdominal surgery. The primary comparison asks whether platelet-free indices (NLR, SIRI) discriminate in-hospital death better than platelet-containing indices (SII, PIV) in paired AUC comparisons. eICU-CRD provides a direction-consistency analysis, not external validation; calibration and decision curves are descriptive and do not establish clinical utility.

This package reads local Parquet or CSV files with in-process DuckDB. No PostgreSQL server, port, password or client tool is required. No raw patient records or row-level extracts are included. This archive contains only the analysis code, documentation, environment records, tests and frozen aggregate outputs; manuscript additional files are distributed separately with the submission package.

Package version: DuckDB migration 1.2.1, 2026-12-22

## Fast reproducibility check

- Data: MIMIC-IV v3.1 and eICU-CRD v2.0 from PhysioNet; schema names mimiciv_hosp, mimiciv_derived and eicu_crd.
- Python 3.9 or newer with the packages in environment/requirements-analysis.txt (duckdb==1.5.5, pillow==13.0.0, matplotlib==3.11.2).
- R 4.6.1 with data.table, pROC and survRM2 (also survival).
- Put the data folder at ./data, pass --data-dir <dir>, or copy run_platelet_config.ini.example to run_platelet_config.ini and set [data] dir.
- Preflight only: python run_platelet_all.py --preflight
- Fast logic check: python run_platelet_all.py --data-dir <dir> --skip-bootstrap --verify
- Full run with all bootstrap analyses: python run_platelet_all.py --data-dir <dir> --verify

A successful full run ends with VERIFY RESULT: PASS and copies the 47 verified aggregate tables to results/. Row-level intermediates stay under outputs/interim/ on the local machine.

## Contents

| Path | What it holds |
|---|---|
| run_platelet_all.py | Cross-platform DuckDB master pipeline with 16 ordered stages (15 required + optional stage 21) |
| run_platelet_all.cmd, run_platelet_all.ps1, run_platelet_all.sh | One-command launchers for Windows and macOS/Linux |
| run_platelet_config.ini.example | Optional local data-folder and Rscript path template |
| sql/ | DuckDB extraction SQL: roster queries, codebooks, available-case index, strict five-index panel, eICU panels and panel admissions |
| R/ | Numbered analysis stages 01-15 and optional 21, plus 00_common.R path and IO helpers |
| figures/ | Public ROC and aggregate figure builder |
| tests/ | Expected-output verifier, syntax parser and R helper tests |
| docs/ | Data setup guide |
| environment/ | Exact Python requirement and environment notes |
| expected_output/ | 47 frozen aggregate CSV outputs used by the verifier |
| MANIFEST.csv | File list with byte sizes and SHA-256 hashes for this archive |
| install_pkgs.R, session_info.txt, DATA_DICTIONARY.txt | R dependency installer, session record and variable dictionary |

## Stages

| Stage | Script | What it does | Key output |
|---|---|---|---|
| 01 | R/01_extract_roster.R plus sql/cbc_available_case.sql, cbc_roster_*.sql | Query A candidate panels, Query B 2,376-stay roster, ICD-9/ICD-10 codebooks and 886-row available-case index | outputs/interim/cohort_roster_2376.csv, cbc_available_case_index.csv and codebooks |
| 02 | R/02_extract_index_panel.R plus sql/cbc_export_v2.sql | Strict five-index panel (879 stays / 87 deaths) | outputs/interim/cbc_export_v2.csv |
| 03 | R/03_paired_analysis.R | Correlations, single AUCs, paired DeLong, bootstrap and RMST | outputs/tables/table2_single_auc.csv, table3_paired_delta*.csv, table3b_bootstrap_ci_v2.csv |
| 04 | R/04_valid_paired_comparisons.R | Final 879-sample paired DeLong and 2,000-replicate bootstrap, PLR | outputs/tables/table3_paired_delta_v2.csv and bootstrap CI |
| 05 | R/05_lymphocyte_auc.R | Lymphocyte and neutrophil single-AUC positive controls | lymphocyte_auc_positive_control.csv |
| 06 | R/06_lymphocyte_vs_nlr.R | NLR versus lymphocyte paired DeLong | lymphocyte_vs_nlr_paired_delong.csv |
| 07 | R/07_available_case_analysis.R | Available-case analysis across the 2,376-stay roster | available_case_*.csv |
| 08 | R/08_review_sensitivity.R | Absolute-first versus latest-panel selection sensitivity | cbc_panel_selection_*.csv |
| 09 | R/09_reviewer_additional.R | PLR, platelet AUC and all-absolute subgroup comparisons | reviewer_additional_results.csv |
| 10 | R/10_ipw_dual_ps.R | Dual propensity models, overlap/IPW weighted AUC, diagnostics, balance and bootstrap | ipw_*.csv |
| 11 | R/11_complete_submission_tables.R | Paper-format Table 2 and Table 3 with frozen-delta cross-checks | Table2_single_auc_paper.csv, Table3_paired_auc_paper.csv |
| 12 | R/12_figure1_flow.R | Two-panel MIMIC/eICU flow diagram | outputs/figures/Figure1_flow.png |
| 13 | R/13_eicu_extract_panels.R plus sql/eicu_extract_panels.sql | SICU first-visit adult complete five-item panels | outputs/interim/eicu_sicu_aligned_panels.csv |
| 14 | R/14_eicu_analysis.R | eICU QC, index derivation, single AUC, paired DeLong/bootstrap, pre-window sensitivity and eICU-versus-MIMIC comparison | eicu_*.csv |
| 15 | R/15_table1_baseline.R plus sql/panel_admissions.sql | Baseline table from local panel admissions | table1_baseline_long.csv and related baseline tables |
| 21 | R/21_reclassification_winsorization.R | Optional post hoc reclassification and winsorization extension | optional aggregate tables |

## Software requirements

- Python 3.9 or newer with duckdb==1.5.5, pillow==13.0.0 and matplotlib==3.11.2; see environment/requirements-analysis.txt.
- R 4.6.1 with data.table, pROC and survRM2. Rscript install_pkgs.R installs the required CRAN packages; session_info.txt records the environment of record.
- Local MIMIC-IV v3.1 and eICU-CRD v2.0 tables in Parquet, .csv.gz or .csv format. See docs/DATA_SETUP.md.
- No PostgreSQL installation or client is required.

## One-command reproduction

Put the local data folder at ./data (default) or configure it with --data-dir, the PLATELET_DATA_DIR environment variable, or [data] dir in run_platelet_config.ini.

Windows Command Prompt or double-click:

    run_platelet_all.cmd

Windows PowerShell:

    .\run_platelet_all.ps1

macOS or Linux:

    bash run_platelet_all.sh
    ./run_platelet_all.sh

Direct Python call:

    python run_platelet_all.py --data-dir /path/to/data --verify

The runner opens local Parquet/CSV files as in-memory DuckDB views, runs extraction SQL into outputs/interim/, runs the numbered R stages, checks expected_output and copies verified tables to results/. Logs are under outputs/logs/.

## Options

- --preflight: check package files, Python/DuckDB, Rscript and required input tables, then exit.
- --list: list stages and the optional flag.
- --dry-run: print planned commands without writing outputs.
- --from N, --to N, --only 3,11: select stages by numeric id.
- --skip-bootstrap: set IPW_RUN_BOOTSTRAP=false for a fast logic check; do not use for final numbers.
- --include-optional: also run optional stage 21.
- --verify: verify expected_output/ against outputs/tables/. Verification is also run by default unless --skip-verify is passed.
- --skip-verify: debugging only.

## Frozen results and verification

The primary complete-case panel has 879 stays and 87 in-hospital deaths. Paired AUC differences are SII versus NLR 0.581 versus 0.690 (delta -0.109, DeLong p approximately 1.19e-6) and PIV versus SIRI 0.573 versus 0.661 (delta -0.087, p approximately 1.15e-7). Single-marker AUCs in the 879-stay panel are NLR 0.690, lymphocyte 0.687, platelet 0.669, SIRI 0.661, SII 0.581, PIV 0.573 and PLR 0.544. Baseline IPW weighted deltas are +0.122 and +0.094 with maximum absolute SMD 0.019. The eICU direction-consistency analysis includes 2,855 patients and 276 deaths, with paired deltas -0.055 and -0.037.

The verifier compares all 47 expected_output CSV files with outputs/tables/ using numeric tolerance 1e-9 and row order ignored. A successful run prints VERIFY RESULT: PASS.

## Data access and privacy

MIMIC-IV v3.1 and eICU-CRD v2.0 require PhysioNet credentialing and a signed data use agreement; neither database nor row-level extracts are redistributed. outputs/interim/ retains PhysioNet pseudo-identifiers and must stay in the access-controlled local environment. Only aggregate tables in expected_output/ and results/ should be shared. Observational results describe associations and discrimination, not causal effects or clinical utility.

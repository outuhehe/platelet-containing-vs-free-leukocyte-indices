# Data setup for the DuckDB pipeline

This package reads local Parquet/CSV files with in-process DuckDB. No PostgreSQL server is required.

## Source data

Obtain MIMIC-IV v3.1 and eICU-CRD v2.0 from PhysioNet under the applicable data use agreement. The analysis needs the following tables:

- `mimiciv_hosp`: patients, admissions, labevents, diagnoses_icd, procedures_icd, d_icd_procedures
- `mimiciv_derived`: charlson
- `eicu_crd`: patient, lab

`mimiciv_derived.charlson` can be obtained from the MIMIC Code Repository derived concepts or exported from an existing local MIMIC-IV derived schema. The SQL files use the v3.1 column names.

## Accepted file formats

For each schema/table pair, place one of these under the data directory:

- `<data-dir>/mimiciv_hosp/<table>.parquet`
- `<data-dir>/mimiciv_hosp/<table>.csv.gz`
- `<data-dir>/mimiciv_hosp/<table>.csv`
- or a folder `<data-dir>/mimiciv_hosp/<table>/*.parquet`

The runner also accepts schema aliases `hosp`, `derived`, and `eicu`. Flat names such as `mimiciv_hosp.patients.parquet` are accepted too.

## Run

```text
python run_platelet_all.py --data-dir /path/to/local/data --preflight
python run_platelet_all.py --data-dir /path/to/local/data --verify
```

On Windows, edit `run_platelet_config.ini` and run `run_platelet_all.cmd`. On macOS/Linux, run `./run_platelet_all.sh`.

## Privacy

Raw patient-level tables and row-level intermediates under `outputs/interim/` stay on the local machine. Do not commit `data/` or `outputs/interim/` to a public repository. Only aggregate outputs may be shared.

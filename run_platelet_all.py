#!/usr/bin/env python3
# run_platelet_all.py
# Cross-platform master pipeline for the platelet-containing vs platelet-free
# leukocyte index study. Reads local Parquet/CSV files through in-process
# DuckDB, runs the original R stages, and verifies aggregate expected outputs.
# No database server is required. ASCII only.

from __future__ import annotations

import argparse
import configparser
import csv
import glob
import hashlib
import json
import locale
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

try:
    import duckdb
except Exception:
    duckdb = None


REQUIRED_TABLES = [
    ("mimiciv_hosp", "patients"),
    ("mimiciv_hosp", "admissions"),
    ("mimiciv_hosp", "labevents"),
    ("mimiciv_hosp", "diagnoses_icd"),
    ("mimiciv_hosp", "procedures_icd"),
    ("mimiciv_hosp", "d_icd_procedures"),
    ("mimiciv_derived", "charlson"),
    ("eicu_crd", "patient"),
    ("eicu_crd", "lab"),
]

PACKAGE_REQUIRED_FILES = [
    "sql/cbc_available_case.sql",
    "sql/cbc_roster_query_b.sql",
    "sql/cbc_roster_icd9.sql",
    "sql/cbc_roster_icd10.sql",
    "sql/cbc_roster_index.sql",
    "sql/cbc_export_v2.sql",
    "sql/eicu_extract_panels.sql",
    "sql/panel_admissions.sql",
    "R/00_common.R",
    "R/01_extract_roster.R",
    "R/02_extract_index_panel.R",
    "R/13_eicu_extract_panels.R",
    "R/15_table1_baseline.R",
    "tests/verify_expected_outputs.py",
    "docs/DATA_SETUP.md",
    "environment/requirements-analysis.txt",
]

SCHEMA_ALIASES = {
    "mimiciv_hosp": ["mimiciv_hosp", "hosp"],
    "mimiciv_icu": ["mimiciv_icu", "icu"],
    "mimiciv_derived": ["mimiciv_derived", "derived"],
    "eicu_crd": ["eicu_crd", "eicu", "eicu-crd"],
}

STAGES = [
    {"stage": 1, "kind": "r", "script": "R/01_extract_roster.R", "extract": "roster"},
    {"stage": 2, "kind": "r", "script": "R/02_extract_index_panel.R", "extract": "panel"},
    {"stage": 3, "kind": "r", "script": "R/03_paired_analysis.R"},
    {"stage": 4, "kind": "r", "script": "R/04_valid_paired_comparisons.R"},
    {"stage": 5, "kind": "r", "script": "R/05_lymphocyte_auc.R"},
    {"stage": 6, "kind": "r", "script": "R/06_lymphocyte_vs_nlr.R"},
    {"stage": 7, "kind": "r", "script": "R/07_available_case_analysis.R"},
    {"stage": 8, "kind": "r", "script": "R/08_review_sensitivity.R"},
    {"stage": 9, "kind": "r", "script": "R/09_reviewer_additional.R"},
    {"stage": 10, "kind": "r", "script": "R/10_ipw_dual_ps.R"},
    {"stage": 11, "kind": "r", "script": "R/11_complete_submission_tables.R"},
    {"stage": 12, "kind": "r", "script": "R/12_figure1_flow.R"},
    {"stage": 13, "kind": "r", "script": "R/13_eicu_extract_panels.R", "extract": "eicu"},
    {"stage": 14, "kind": "r", "script": "R/14_eicu_analysis.R"},
    {"stage": 15, "kind": "r", "script": "R/15_table1_baseline.R", "extract": "table1"},
    {"stage": 21, "kind": "r", "script": "R/21_reclassification_winsorization.R", "optional": True},
]


def decode_bytes(data: bytes) -> str:
    encs = ["utf-8", locale.getpreferredencoding(False) or "utf-8", "latin-1"]
    seen = set()
    for enc in encs:
        if not enc or enc in seen:
            continue
        seen.add(enc)
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def read_config(path: Path) -> configparser.ConfigParser:
    cp = configparser.ConfigParser()
    if path.is_file():
        cp.read(str(path), encoding="utf-8")
    return cp


def cfg_get(cp: configparser.ConfigParser, section: str, key: str, default: str = "") -> str:
    try:
        value = cp.get(section, key)
    except Exception:
        return default
    return value.strip() if isinstance(value, str) else default


def pick(cli_value, env_name: str, cfg_value: str, default: str) -> str:
    if cli_value is not None and str(cli_value).strip() != "":
        return str(cli_value).strip()
    env_value = os.environ.get(env_name)
    if env_value is not None and env_value.strip() != "":
        return env_value.strip()
    if cfg_value is not None and str(cfg_value).strip() != "":
        return str(cfg_value).strip()
    return default


def glob_paths(patterns):
    found = []
    for pattern in patterns:
        if not pattern:
            continue
        for item in sorted(glob.glob(pattern), reverse=True):
            if item and os.path.isfile(item):
                found.append(item)
    return found


def resolve_executable(explicit: str, command_names, candidates) -> str:
    if explicit:
        exp = os.path.expanduser(explicit)
        if os.path.isfile(exp):
            return os.path.abspath(exp)
        found = shutil.which(explicit)
        if found:
            return found
        raise RuntimeError("Executable not found: " + explicit)
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    for name in command_names:
        found = shutil.which(name)
        if found:
            return found
    return ""


def find_rscript(explicit: str) -> str:
    patterns = []
    if os.name == "nt":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        local = os.environ.get("LOCALAPPDATA", "")
        patterns += [
            os.path.join(pf, "R", "R-*", "bin", "Rscript.exe"),
            os.path.join(local, "R", "R-*", "bin", "Rscript.exe"),
            os.path.join(local, "Programs", "R", "R-*", "bin", "Rscript.exe"),
            r"D:\R\R-*\bin\Rscript.exe",
            r"D:\R-*\bin\Rscript.exe",
            r"C:\R-*\bin\Rscript.exe",
        ]
        explicit_candidates = [
            os.path.join(pf, "R", "R-4.6.1", "bin", "Rscript.exe"),
            os.path.join(pf, "R", "R-4.5.1", "bin", "Rscript.exe"),
        ]
    else:
        patterns += [
            "/Library/Frameworks/R.framework/Resources/bin/Rscript",
            "/usr/lib/R/bin/Rscript",
            "/opt/homebrew/opt/r/bin/Rscript",
        ]
        explicit_candidates = [
            "/usr/bin/Rscript",
            "/usr/local/bin/Rscript",
            "/opt/homebrew/bin/Rscript",
        ]
    candidates = glob_paths(patterns) + explicit_candidates
    return resolve_executable(explicit, ["Rscript", "rscript"], candidates)


def split_sql(text: str):
    """Split a DuckDB SQL script on semicolons outside comments and strings."""
    stmts = []
    buf = []
    i = 0
    n = len(text)
    in_s = False
    in_d = False
    while i < n:
        c = text[i]
        if in_s:
            buf.append(c)
            if c == "'":
                if i + 1 < n and text[i + 1] == "'":
                    buf.append("'")
                    i += 2
                    continue
                in_s = False
            i += 1
            continue
        if in_d:
            buf.append(c)
            if c == '"':
                if i + 1 < n and text[i + 1] == '"':
                    buf.append('"')
                    i += 2
                    continue
                in_d = False
            i += 1
            continue
        if c == "-" and i + 1 < n and text[i + 1] == "-":
            j = text.find("\n", i)
            if j < 0:
                break
            buf.append("\n")
            i = j + 1
            continue
        if c == "'":
            in_s = True
            buf.append(c)
            i += 1
            continue
        if c == '"':
            in_d = True
            buf.append(c)
            i += 1
            continue
        if c == ";":
            s = "".join(buf).strip()
            if s:
                stmts.append(s)
            buf = []
            i += 1
            continue
        buf.append(c)
        i += 1
    s = "".join(buf).strip()
    if s:
        stmts.append(s)
    return stmts


def clean_sql(text: str) -> str:
    """Remove comments and trailing semicolons for a single COPY/SELECT body."""
    lines = []
    for ln in text.splitlines():
        if ln.strip().startswith("--"):
            continue
        lines.append(ln)
    return "\n".join(lines).strip().rstrip(";").strip()


class Runner:
    def __init__(self, args, root: Path, config: configparser.ConfigParser):
        self.args = args
        self.root = root
        self.config = config
        self.sql_dir = root / "sql"
        self.r_dir = root / "R"
        self.tests_dir = root / "tests"
        self.out_dir = root / "outputs"
        self.interim_dir = self.out_dir / "interim"
        self.tables_dir = self.out_dir / "tables"
        self.figures_dir = self.out_dir / "figures"
        self.logs_dir = self.out_dir / "logs"
        self.results_dir = root / "results"
        self.stage_timings = []
        self.run_t0 = time.time()
        self.dry_run = bool(args.dry_run)
        data_default = str(root / "data")
        self.data_dir = Path(pick(args.data_dir, "PLATELET_DATA_DIR",
                                  cfg_get(config, "data", "dir"), data_default)).resolve()
        self.rscript = find_rscript(pick(args.rscript, "RSCRIPT",
                                        cfg_get(config, "executables", "rscript"), ""))
        self.env = os.environ.copy()
        self.env["RA_ROOT"] = str(root)
        self.env["MIMIC_PROJ"] = str(root)
        if args.skip_bootstrap:
            self.env["IPW_RUN_BOOTSTRAP"] = "false"
        else:
            self.env.pop("IPW_RUN_BOOTSTRAP", None)
        self.con = None
        self.duckdb_version = ""
        self.log_path = self.logs_dir / "run_all.log"

    def append_run_log(self, line: str) -> None:
        with open(self.log_path, "a", encoding="ascii") as fh:
            fh.write(line + "\n")

    def log_timing(self, tag: str, seconds: float) -> None:
        self.stage_timings.append({"tag": tag, "seconds": round(seconds, 3)})

    def table_source(self, schema: str, table: str):
        dirs = SCHEMA_ALIASES.get(schema, [schema])
        exts = [".parquet", ".csv.gz", ".csv"]
        for d in dirs:
            base = self.data_dir / d
            for ext in exts:
                p = base / (table + ext)
                if p.is_file():
                    kind = "parquet" if ext == ".parquet" else "csv"
                    return kind, str(p).replace("\\", "/")
            sub = base / table
            if sub.is_dir():
                parts = sorted(sub.glob("*.parquet"))
                if parts:
                    return "parquet", str(sub / "*.parquet").replace("\\", "/")
        for d in dirs:
            for ext in exts:
                p = self.data_dir / (d + "." + table + ext)
                if p.is_file():
                    kind = "parquet" if ext == ".parquet" else "csv"
                    return kind, str(p).replace("\\", "/")
        return None

    def make_view(self, schema: str, table: str, source) -> None:
        kind, path = source
        esc = path.replace("'", "''")
        if kind == "parquet":
            src = "read_parquet('{}', union_by_name=true)".format(esc)
        else:
            src = "read_csv_auto('{}', header=true, union_by_name=true)".format(esc)
        self.con.execute("CREATE SCHEMA IF NOT EXISTS " + schema)
        self.con.execute("CREATE OR REPLACE VIEW {}.{} AS SELECT * FROM {}".format(schema, table, src))

    def missing_data_message(self, missing) -> str:
        return "\n".join([
            "Missing required input tables under {}: {}".format(self.data_dir, ", ".join(missing)),
            "Expected layout:",
            "  <data-dir>/mimiciv_hosp/<table>.parquet|.csv.gz|.csv",
            "  <data-dir>/mimiciv_derived/<table>.parquet|.csv.gz|.csv",
            "  <data-dir>/eicu_crd/<table>.parquet|.csv.gz|.csv",
            "Aliases hosp, icu, derived and eicu are accepted. See docs/DATA_SETUP.md.",
        ])

    def prepare_duckdb(self) -> None:
        if duckdb is None:
            raise RuntimeError(
                "Python package 'duckdb' is not installed. Install it with: "
                "python -m pip install duckdb==1.5.5"
            )
        if self.con is not None:
            return
        self.duckdb_version = getattr(duckdb, "__version__", "unknown")
        self.env["DUCKDB_VERSION"] = self.duckdb_version
        self.con = duckdb.connect(":memory:")
        self.con.execute("SET preserve_insertion_order=false")
        try:
            cpu = os.cpu_count() or 2
            self.con.execute("SET threads=" + str(max(1, min(cpu, 8))))
        except Exception:
            pass
        missing = []
        found = []
        for schema, table in REQUIRED_TABLES:
            src = self.table_source(schema, table)
            if src is None:
                missing.append("{}.{}".format(schema, table))
            else:
                found.append((schema, table, src))
        if missing:
            raise RuntimeError(self.missing_data_message(missing))
        for schema, table, src in found:
            self.make_view(schema, table, src)
        for schema in ("work_platelet",):
            self.con.execute("CREATE SCHEMA IF NOT EXISTS " + schema)

    def check_package_files(self) -> None:
        missing = [rel for rel in PACKAGE_REQUIRED_FILES if not (self.root / rel).is_file()]
        if missing:
            raise RuntimeError("Missing required package files: " + ", ".join(missing))

    def run_preflight(self) -> None:
        print("PREFLIGHT  checking package files and local data files")
        self.check_package_files()
        if duckdb is None:
            raise RuntimeError(
                "Python package 'duckdb' is not installed. Install it with: "
                "python -m pip install duckdb==1.5.5"
            )
        self.prepare_duckdb()
        self.tables_dir.mkdir(parents=True, exist_ok=True)
        self.figures_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        for schema, table in REQUIRED_TABLES:
            try:
                self.con.execute("SELECT * FROM {}.{} LIMIT 0".format(schema, table)).fetchall()
            except Exception as exc:
                raise RuntimeError("Cannot read {}.{}: {}".format(schema, table, exc))
        print("PREFLIGHT  data directory: {}".format(self.data_dir))
        print("PREFLIGHT  DuckDB version: {}".format(self.duckdb_version))
        print("PREFLIGHT RESULT: PASS")

    def write_csv_result(self, sql_text: str, out_path: Path, label: str) -> int:
        clean = clean_sql(sql_text)
        res = self.con.execute(clean)
        if res.description is None:
            raise RuntimeError("Query returned no result set: " + label)
        header = [d[0] for d in res.description]
        rows = res.fetchall()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            writer.writerow(header)
            for row in rows:
                writer.writerow(["" if v is None else (format(v, ".15g") if isinstance(v, float) else str(v)) for v in row])
        print("  wrote {} rows={} cols={} -> {}".format(label, len(rows), len(header), out_path.name))
        return len(rows)

    def read_sql_file(self, rel: str) -> str:
        p = self.root / rel
        if not p.is_file():
            raise RuntimeError("Missing SQL file: " + str(p))
        return p.read_text(encoding="utf-8")

    def execute_copy_file(self, rel: str, label: str) -> None:
        text = self.read_sql_file(rel)
        stmts = split_sql(text)
        for stmt in stmts:
            self.con.execute(stmt)
        print("  ran {} ({})".format(label, rel))

    def extract_roster(self) -> None:
        t0 = time.time()
        qa_text = self.read_sql_file("sql/cbc_available_case.sql")
        marker = "-- QUERY B:"
        idx = qa_text.find(marker)
        if idx < 0:
            raise RuntimeError("Could not find -- QUERY B: marker in sql/cbc_available_case.sql")
        query_a = qa_text[:idx]
        n_a = self.write_csv_result(query_a, self.interim_dir / "cbc_available_case_panels.csv", "Query A panels")
        n_b = self.write_csv_result(self.read_sql_file("sql/cbc_roster_query_b.sql"),
                                    self.interim_dir / "cohort_roster_2376.csv", "Query B roster")
        n_i9 = self.write_csv_result(self.read_sql_file("sql/cbc_roster_icd9.sql"),
                                     self.interim_dir / "D2_ICD9_45_46_codebook.csv", "ICD9 codebook")
        n_i10 = self.write_csv_result(self.read_sql_file("sql/cbc_roster_icd10.sql"),
                                      self.interim_dir / "ICD10_actual_target_codes.csv", "ICD10 codebook")
        n_idx = self.write_csv_result(self.read_sql_file("sql/cbc_roster_index.sql"),
                                      self.interim_dir / "cbc_available_case_index.csv", "Available-case index")
        msg = "stage 01 extraction: QueryA={} QueryB={} ICD9={} ICD10={} index={}".format(
            n_a, n_b, n_i9, n_i10, n_idx)
        print("  " + msg)
        with open(self.logs_dir / "01_duckdb_extraction.txt", "w", encoding="ascii") as fh:
            fh.write(msg + "\n")
        self.log_timing("s001_extract", time.time() - t0)

    def extract_panel(self) -> None:
        t0 = time.time()
        n = self.write_csv_result(self.read_sql_file("sql/cbc_export_v2.sql"),
                                  self.interim_dir / "cbc_export_v2.csv", "Strict five-index panel")
        msg = "stage 02 extraction: rows={}".format(n)
        print("  " + msg)
        with open(self.logs_dir / "02_duckdb_extraction.txt", "w", encoding="ascii") as fh:
            fh.write(msg + "\n")
        self.log_timing("s002_extract", time.time() - t0)

    def extract_eicu(self) -> None:
        t0 = time.time()
        n = self.write_csv_result(self.read_sql_file("sql/eicu_extract_panels.sql"),
                                  self.interim_dir / "eicu_sicu_aligned_panels.csv", "eICU aligned panels")
        msg = "stage 13 extraction: rows={}".format(n)
        print("  " + msg)
        with open(self.logs_dir / "13_duckdb_extraction.txt", "w", encoding="ascii") as fh:
            fh.write(msg + "\n")
        self.log_timing("s013_extract", time.time() - t0)

    def prepare_table1(self) -> None:
        t0 = time.time()
        self.execute_copy_file("sql/panel_admissions.sql", "panel admissions")
        self.log_timing("s015_extract", time.time() - t0)

    def prepare_stage(self, stage) -> None:
        key = stage.get("extract")
        if not key:
            return
        if key == "roster":
            self.extract_roster()
        elif key == "panel":
            self.extract_panel()
        elif key == "eicu":
            self.extract_eicu()
        elif key == "table1":
            self.prepare_table1()
        else:
            raise RuntimeError("Unknown extraction key: " + key)

    def run_stream(self, cmd, tag: str, out_stem: str) -> None:
        out_path = self.logs_dir / (out_stem + ".txt")
        t0 = time.time()
        with open(out_path, "wb") as fh:
            try:
                proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    env=self.env, cwd=str(self.root),
                )
            except FileNotFoundError as exc:
                raise RuntimeError("Command not found for {}: {}".format(tag, exc))
            if proc.stdout is None:
                raise RuntimeError("No stdout pipe for " + tag)
            for raw in iter(proc.stdout.readline, b""):
                fh.write(raw)
                text = decode_bytes(raw)
                sys.stdout.write(text)
                sys.stdout.flush()
            rc = proc.wait()
        elapsed = time.time() - t0
        if rc != 0:
            self.append_run_log("FAILED {} {:.1f}s rc={}".format(tag, elapsed, rc))
            raise RuntimeError("Command failed ({}): {}; see {}".format(rc, tag, out_path))
        self.log_timing(tag, elapsed)
        self.append_run_log("DONE {} {:.1f}s".format(tag, elapsed))
        print("  done {} in {:.1f}s".format(tag, elapsed))

    def run_stage(self, stage) -> None:
        sid = int(stage["stage"])
        script = stage["script"]
        if stage.get("optional") and not self.args.include_optional:
            print("SKIP  [{:>2}] {} (optional stage; use --include-optional)".format(sid, script))
            return
        if self.dry_run:
            print("DRY   [{:>2}] R {} (extract={})".format(sid, script, stage.get("extract", "-")))
            return
        self.append_run_log("START {:>2} R {} (extract={})".format(sid, script, stage.get("extract", "-")))
        t0 = time.time()
        if stage.get("extract"):
            self.prepare_stage(stage)
        if not self.rscript:
            raise RuntimeError("Rscript not found. Install R or pass --rscript / set RSCRIPT.")
        tag = "s{:03d}_{}".format(sid, Path(script).stem)
        self.run_stream([self.rscript, str(self.root / script)], tag, Path(script).stem)
        print("  stage [{:>2}] ok in {:.1f}s".format(sid, time.time() - t0))

    def selected_stages(self):
        stages = STAGES
        if self.args.only:
            ids = set(int(x) for x in self.args.only.split(",") if x.strip())
            stages = [s for s in stages if int(s["stage"]) in ids]
        if self.args.start_at is not None:
            stages = [s for s in stages if int(s["stage"]) >= int(self.args.start_at)]
        if self.args.stop_at is not None:
            stages = [s for s in stages if int(s["stage"]) <= int(self.args.stop_at)]
        return stages

    def verify_outputs(self) -> bool:
        helper = self.tests_dir / "verify_expected_outputs.py"
        if not helper.is_file():
            raise RuntimeError("Missing verifier: " + str(helper))
        cmd = [sys.executable, str(helper), "--root", str(self.root)]
        if self.args.skip_bootstrap:
            cmd.append("--skip-bootstrap")
        self.run_stream(cmd, "verify_expected", "verify_expected_outputs")
        self.collect_results()
        return True

    def collect_results(self) -> None:
        expected_dir = self.root / "expected_output"
        expected_csv = sorted(expected_dir.glob("*.csv")) if expected_dir.is_dir() else []
        self.results_dir.mkdir(parents=True, exist_ok=True)
        bootstrap_outputs = set(["ipw_bootstrap_ci.csv",
                                 "ipw_outcome_conditioned_bootstrap_ci.csv"])
        copied = 0
        for src in expected_csv:
            if self.args.skip_bootstrap and src.name in bootstrap_outputs:
                continue
            dst = self.results_dir / src.name
            cand = self.tables_dir / src.name
            if not cand.is_file():
                raise RuntimeError("Missing output for results directory: " + src.name)
            shutil.copy2(str(cand), str(dst))
            copied += 1
        print("RESULTS  copied {} verified CSVs to {}".format(copied, self.results_dir))

    def write_summary(self, verified: bool) -> None:
        items = []
        if self.results_dir.is_dir():
            for path in sorted(self.results_dir.glob("*.csv")):
                data = path.read_bytes()
                items.append({"file": path.name, "bytes": len(data),
                              "sha256": hashlib.sha256(data).hexdigest()})
        summary = {
            "status": "PASS" if verified else "COMPLETED",
            "seconds": round(time.time() - self.run_t0, 3),
            "root": str(self.root),
            "outputs_dir": "outputs",
            "results_dir": "results" if self.results_dir.is_dir() else "",
            "engine": "duckdb",
            "duckdb_version": self.duckdb_version,
            "data_dir": str(self.data_dir),
            "rscript": self.rscript,
            "python": sys.executable,
            "python_version": sys.version.split()[0],
            "platform": sys.platform,
            "skip_bootstrap": bool(self.args.skip_bootstrap),
            "timings": self.stage_timings,
            "results": items,
        }
        path = self.out_dir / "run_summary.json"
        text = json.dumps(summary, indent=2, sort_keys=True) + "\n"
        with open(path, "w", encoding="ascii") as fh:
            fh.write(text)
        print("SUMMARY  wrote {}".format(path))

    def run(self) -> int:
        os.chdir(str(self.root))
        print("Project root: {}".format(self.root))
        print("Engine: DuckDB (in-process; no database server)")
        print("Data dir: {}".format(self.data_dir))
        print("Rscript: {}".format(self.rscript or "<not found>"))
        print("Python: {}".format(sys.executable))
        if self.args.list:
            for s in STAGES:
                extra = "  [optional]" if s.get("optional") else ""
                print("{:>4}  R  {}{}".format(s["stage"], s["script"], extra))
            return 0
        if not self.dry_run:
            for d in (self.interim_dir, self.tables_dir, self.figures_dir, self.logs_dir):
                d.mkdir(parents=True, exist_ok=True)
            for stale in ("run_all.log",):
                p = self.logs_dir / stale
                if p.exists():
                    p.unlink()
            self.append_run_log("START {}".format(time.strftime("%Y-%m-%d %H:%M:%S")))
            self.append_run_log("ENGINE DUCKDB {}".format(self.duckdb_version or ""))
            self.append_run_log("DATADIR {}".format(self.data_dir))
        if self.args.preflight:
            self.run_preflight()
            return 0
        stages = self.selected_stages()
        need_extract = any(s.get("extract") for s in stages)
        if need_extract and not self.dry_run:
            self.run_preflight()
        else:
            self.check_package_files()
        if self.args.dry_run:
            print("DRY RUN: {} stage(s) selected".format(len(stages)))
        for stage in stages:
            self.run_stage(stage)
        if self.con is not None:
            self.con.close()
            self.con = None
        verified = False
        if not self.args.skip_verify:
            verified = self.verify_outputs()
        if not self.dry_run:
            self.write_summary(verified)
            self.append_run_log("FINISHED {:.1f}s".format(time.time() - self.run_t0))
        print("DONE. Private outputs are in {}".format(self.out_dir))
        return 0


def build_parser():
    p = argparse.ArgumentParser(description="Run the platelet study pipeline with DuckDB.")
    p.add_argument("--project-root", default=None, help="Package folder; defaults to RA_ROOT or this script's folder.")
    p.add_argument("--config", default=None, help="Optional INI config; defaults to run_platelet_config.ini beside this script.")
    p.add_argument("--data-dir", default=None, help="Folder holding mimiciv_hosp, mimiciv_derived and eicu_crd files.")
    p.add_argument("--rscript", default=None, help="Path to Rscript.")
    p.add_argument("--dry-run", action="store_true", help="Print planned commands without running them.")
    p.add_argument("--preflight", action="store_true", help="Check tools, DuckDB and required input files, then exit.")
    p.add_argument("--list", action="store_true", help="List all stages and exit.")
    p.add_argument("--from", dest="start_at", type=int, default=None, help="Start at this stage number.")
    p.add_argument("--to", dest="stop_at", type=int, default=None, help="Stop at this stage number.")
    p.add_argument("--only", default=None, help="Comma-separated stage numbers to run.")
    p.add_argument("--skip-bootstrap", action="store_true", help="Set IPW_RUN_BOOTSTRAP=false for a fast logic check.")
    p.add_argument("--include-optional", action="store_true", help="Also run optional stage 21.")
    p.add_argument("--verify", action="store_true", help="Verify expected_output against outputs/tables after the stages.")
    p.add_argument("--skip-verify", action="store_true", help="Skip expected-output verification.")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    default_root = Path(__file__).resolve().parent
    root = Path(args.project_root or os.environ.get("RA_ROOT") or default_root).resolve()
    cfg_path = Path(args.config).resolve() if args.config else (root / "run_platelet_config.ini")
    if args.config and not cfg_path.is_file():
        print("ERROR: config file not found: {}".format(cfg_path), file=sys.stderr)
        return 1
    config = read_config(cfg_path)
    if cfg_path.is_file():
        print("Config: {}".format(cfg_path))
    try:
        runner = Runner(args, root, config)
        return runner.run()
    except Exception as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
# verify_expected_outputs.py
# Compare generated CSV files in out/ with expected_output/ using numeric
# tolerance 1e-9 after canonical row sorting. Exit code 0 means all files match.
# Standard library only. ASCII output.

import csv
import argparse
import hashlib
import os
import sys


def project_root():
    env = os.environ.get("RA_ROOT") or os.environ.get("MIMIC_PROJ")
    if env:
        return env
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_csv(path):
    with open(path, "r", newline="", encoding="utf-8-sig") as fh:
        return list(csv.reader(fh))


def parse_num(value):
    try:
        return float(value)
    except Exception:
        return None


def cell_equal(a, b):
    if a == b:
        return True
    fa = parse_num(a)
    fb = parse_num(b)
    if fa is None or fb is None:
        return False
    scale = max(1.0, abs(fa), abs(fb))
    return abs(fa - fb) <= 1e-9 * scale


def row_key(row):
    out = []
    for cell in row:
        f = parse_num(cell)
        if f is not None and cell.strip() != "":
            out.append("{:.10g}".format(f))
        else:
            out.append(cell)
    return "\x1f".join(out)


def find_generated(root, name):
    p1 = os.path.join(root, "outputs", "tables", name)
    if os.path.exists(p1):
        return p1
    p2 = os.path.join(root, "outputs", "figures", name)
    if os.path.exists(p2):
        return p2
    p3 = os.path.join(root, "docs", name)
    if os.path.exists(p3):
        return p3
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    ap.add_argument("--skip-bootstrap", action="store_true",
                    help="Skip the two IPW bootstrap CI outputs not produced in fast mode.")
    args = ap.parse_args()
    root = os.path.abspath(args.root) if args.root else project_root()
    exp_dir = os.path.join(root, "expected_output")
    if not os.path.isdir(exp_dir):
        print("FAIL: expected_output directory not found:", exp_dir)
        return 1
    names = sorted(n for n in os.listdir(exp_dir) if n.lower().endswith(".csv"))
    exact = 0
    pass_rows = 0
    skipped = 0
    bootstrap_outputs = set(["ipw_bootstrap_ci.csv",
                             "ipw_outcome_conditioned_bootstrap_ci.csv"])
    failed = []
    for name in names:
        if args.skip_bootstrap and name in bootstrap_outputs:
            print("SKIP bootstrap", name)
            skipped += 1
            continue
        pe = os.path.join(exp_dir, name)
        po = find_generated(root, name)
        if not po:
            failed.append((name, "missing generated file"))
            continue
        be = open(pe, "rb").read()
        bo = open(po, "rb").read()
        if hashlib.sha256(be).hexdigest() == hashlib.sha256(bo).hexdigest():
            exact += 1
            pass_rows += 1
            print("OK exact", name)
            continue
        a = load_csv(pe)
        b = load_csv(po)
        if not a or not b:
            failed.append((name, "empty csv"))
            continue
        if len(a) != len(b):
            failed.append((name, "row count {} vs {}".format(len(a), len(b))))
            continue
        if a[0] != b[0]:
            failed.append((name, "header differs"))
            continue
        a2 = sorted(a[1:], key=row_key)
        b2 = sorted(b[1:], key=row_key)
        bad = None
        for i, (ra, rb) in enumerate(zip(a2, b2)):
            if len(ra) != len(rb):
                bad = "row {} column count differs".format(i + 1)
                break
            for j, (ca, cb) in enumerate(zip(ra, rb)):
                if not cell_equal(ca, cb):
                    bad = "row {} col {}: {!r} vs {!r}".format(i + 1, a[0][j], ca[:40], cb[:40])
                    break
            if bad:
                break
        if bad:
            failed.append((name, bad))
        else:
            pass_rows += 1
            print("OK numeric", name)
    print("")
    print("VERIFY SUMMARY: total={} passed={} exact_bytes={} failed={} skipped={}".format(len(names) - skipped, pass_rows, exact, len(failed), skipped))
    if failed:
        for name, why in failed:
            print("FAIL", name, why)
        print("VERIFY RESULT: FAIL")
        return 1
    print("VERIFY RESULT: PASS (numeric tolerance 1e-9, row order ignored)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
#!/usr/bin/env python3
"""Score an agent run against an answer key.

  python3 tests/score.py results/practice_run.csv tests/practice_answers.csv

Two scores:
  decisions = cases where answer AND reason both match (1 point per case)
  details   = sector + 7 ratio cells, counted only for cases whose correct answer is PASS or FLAG
              (numbers count as correct within +/- 0.01)
"""
import csv
import sys

DETAIL = ["sector", "current_ratio", "debt_to_equity", "interest_coverage",
          "net_margin_pct", "roa_pct", "roe_pct", "ocf_margin_pct"]


def norm(s):
    return " ".join((s or "").strip().strip('"').lower().split())


def same(a, b):
    a, b = norm(a), norm(b)
    try:
        return abs(float(a) - float(b)) <= 0.0101
    except ValueError:
        return a == b


def load(path):
    with open(path, newline="") as f:
        return {norm(r["case_id"]).upper(): r for r in csv.DictReader(f, skipinitialspace=True)}


def main(run_path, key_path):
    run, key = load(run_path), load(key_path)
    dec = det = det_total = 0
    for cid, k in key.items():
        r = run.get(cid)
        if r is None:
            print(f"{cid}: MISSING from run")
            det_total += len(DETAIL) if k["answer"] in ("PASS", "FLAG") else 0
            continue
        ok = same(r.get("answer"), k["answer"]) and same(r.get("reason"), k["reason"])
        dec += ok
        wrong = []
        if not ok:
            wrong.append(f"decision: got '{r.get('answer')}, {r.get('reason')}' expected '{k['answer']}, {k['reason']}'")
        if k["answer"] in ("PASS", "FLAG"):
            for col in DETAIL:
                det_total += 1
                if same(r.get(col), k[col]):
                    det += 1
                else:
                    wrong.append(f"{col}: got '{r.get(col)}' expected '{k[col]}'")
        print(f"{cid}: {'OK' if not wrong else 'WRONG -> ' + ' | '.join(wrong)}")
    print(f"\nDecisions: {dec} of {len(key)}   Details: {det} of {det_total}")


if __name__ == "__main__":
    main(*sys.argv[1:3])

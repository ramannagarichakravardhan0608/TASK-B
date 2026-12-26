from __future__ import annotations
import argparse, json
from pathlib import Path
from .pipeline import fixture_rows, fetch_2023, run_report, FIELDS, PROBLEMS, rule_detect, statistical_detect, LLMReview, inject

ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description="Reproduce Project B data-quality measurements")
    p.add_argument("--source",choices=["fixture","api"],default="fixture")
    p.add_argument("--limit",type=int,default=5000)
    p.add_argument("--out",type=Path,default=ROOT/"results")
    args=p.parse_args(); rows=fixture_rows() if args.source=="fixture" else fetch_2023(args.limit)
    result=run_report(rows,args.out)
    print(f"source={args.source} rows={len(rows)}")
    print(f"wrote {args.out/'measurements.json'}")
    print(f"profile issues={len(result['profile']['issues'])}; measured {len(result['measurements'])} detector/problem combinations")

if __name__=="__main__": main()

#!/usr/bin/env python3
"""
Redrob Intelligent Candidate Discovery & Ranking — submission generator.

Usage:
    python rank.py --candidates ./candidates.jsonl --out ./submission.csv
    python rank.py --candidates ./candidates.jsonl.gz --out ./submission.csv

Pure-stdlib, single streaming pass, CPU-only, no network.
Typical runtime on the full 100K pool: ~60-90 s; memory < 1 GB.
"""

import argparse
import csv
import gzip
import heapq
import json
import sys
import time

from ranker.scoring import score_candidate
from ranker.reasoning import build_reasoning

TOP_K = 100


def open_candidates(path):
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    return open(path, "r", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--top", type=int, default=TOP_K)
    ap.add_argument("--audit", default=None,
                    help="optional JSON file with full score breakdowns for the top K")
    args = ap.parse_args()

    t0 = time.time()
    heap = []          # min-heap of (score, tiebreak_id_desc, record)
    n = 0

    with open_candidates(args.candidates) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            cand = json.loads(line)
            n += 1
            rec = score_candidate(cand)
            # heap key: keep the K best; tie-break candidate_id ASCENDING,
            # which in a min-heap means the *larger* id is evicted first.
            key = (rec["score"], _neg_id(rec["candidate_id"]))
            if len(heap) < args.top:
                heapq.heappush(heap, (key, rec))
            elif key > heap[0][0]:
                heapq.heapreplace(heap, (key, rec))
            if n % 20000 == 0:
                print(f"  scored {n:,} candidates "
                      f"({time.time() - t0:.0f}s)", file=sys.stderr)

    ranked = sorted((rec for _, rec in heap),
                    key=lambda r: (-r["score"], r["candidate_id"]))

    with open(args.out, "w", encoding="utf-8", newline="") as out:
        w = csv.writer(out)
        w.writerow(["candidate_id", "rank", "score", "reasoning"])
        for i, rec in enumerate(ranked, start=1):
            w.writerow([
                rec["candidate_id"],
                i,
                f"{rec['score']:.6f}",
                build_reasoning(rec, i),
            ])

    if args.audit:
        with open(args.audit, "w", encoding="utf-8") as a:
            json.dump([{k: v for k, v in r.items()} for r in ranked],
                      a, indent=1, default=str)

    print(f"Scored {n:,} candidates in {time.time() - t0:.1f}s -> "
          f"top {len(ranked)} written to {args.out}", file=sys.stderr)


def _neg_id(cid):
    # candidate_id ascending wins ties -> store negated numeric id so the
    # min-heap evicts the larger id first and sorting stays deterministic.
    return -int(cid.split("_")[1])


if __name__ == "__main__":
    main()

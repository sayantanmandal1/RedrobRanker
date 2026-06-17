#!/usr/bin/env python3
"""Cut an N-candidate sample from the full candidates.jsonl pool.

Takes a deterministic spread across the file (not just the head) so the
sample contains a realistic mix of strong fits, irrelevant profiles, and
the occasional anomaly — which makes the sandbox demo meaningful.

Usage:
    python sandbox/make_sample.py --candidates ./candidates.jsonl --n 100 --out ./sample_100.jsonl
"""
import argparse
import gzip
import io


def open_maybe_gz(path: str):
    if path.endswith(".gz"):
        return io.TextIOWrapper(gzip.open(path, "rb"), encoding="utf-8")
    return open(path, "r", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", required=True)
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stride", type=int, default=997,
                    help="take every stride-th line (prime default for spread)")
    args = ap.parse_args()

    kept = 0
    with open_maybe_gz(args.candidates) as fin, \
            open(args.out, "w", encoding="utf-8") as fout:
        for i, line in enumerate(fin):
            if i % args.stride == 0 and line.strip():
                fout.write(line if line.endswith("\n") else line + "\n")
                kept += 1
                if kept >= args.n:
                    break

    print(f"Wrote {kept} candidates to {args.out}")


if __name__ == "__main__":
    main()

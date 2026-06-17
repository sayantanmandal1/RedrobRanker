#!/usr/bin/env python3
"""Redrob Ranker — hosted sandbox (Streamlit).

Runs the EXACT same ranking code as the submission (the `ranker/` package)
on a small candidate sample (≤ 100 candidates), end-to-end:
stream → score → integrity check → rank → reasoning → downloadable CSV.

Run locally:
    pip install streamlit
    streamlit run sandbox/app.py
"""
import csv
import io
import json
import os
import sys
import time

import streamlit as st

# make the repo root importable so we reuse the identical ranker package
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ranker.scoring import score_candidate          # noqa: E402
from ranker.reasoning import build_reasoning        # noqa: E402

MAX_CANDIDATES = 100

st.set_page_config(page_title="Redrob Ranker — Sandbox", layout="wide")
st.title("Redrob Ranker — Live Sandbox")
st.caption(
    "Identical code path to the submission: deterministic, stdlib-only, "
    "no network, no LLM. Upload a `.jsonl` file with up to "
    f"{MAX_CANDIDATES} candidate profiles (one JSON object per line)."
)

uploaded = st.file_uploader("Candidate sample (.jsonl)", type=["jsonl", "json", "txt"])

default_path = os.path.join(os.path.dirname(__file__), "..", "sample_100.jsonl")
use_bundled = False
if uploaded is None and os.path.exists(default_path):
    use_bundled = st.checkbox("No file? Use the bundled 100-candidate sample", value=True)

lines = []
if uploaded is not None:
    lines = uploaded.getvalue().decode("utf-8").splitlines()
elif use_bundled:
    with open(default_path, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()

if lines:
    lines = [ln for ln in lines if ln.strip()][:MAX_CANDIDATES]
    st.write(f"Loaded **{len(lines)}** candidates.")

    if st.button("Rank candidates", type="primary"):
        t0 = time.time()
        records, errors = [], 0
        for ln in lines:
            try:
                cand = json.loads(ln)
            except json.JSONDecodeError:
                errors += 1
                continue
            records.append(score_candidate(cand))

        records.sort(key=lambda r: (-r["score"], r["candidate_id"]))
        elapsed = time.time() - t0

        rows = []
        for i, rec in enumerate(records, start=1):
            rows.append({
                "rank": i,
                "candidate_id": rec["candidate_id"],
                "score": round(rec["score"], 6),
                "reasoning": build_reasoning(rec, i),
            })

        st.success(f"Ranked {len(rows)} candidates in {elapsed:.2f}s "
                   f"({errors} malformed lines skipped).")

        st.dataframe(rows, use_container_width=True, height=420)

        # downloadable CSV in exact submission format
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["candidate_id", "rank", "score", "reasoning"])
        for r in rows:
            w.writerow([r["candidate_id"], r["rank"],
                        f"{r['score']:.6f}", r["reasoning"]])
        st.download_button("Download ranking as CSV", buf.getvalue(),
                           file_name="sandbox_submission.csv", mime="text/csv")

        # per-candidate audit drill-down
        st.subheader("Audit a candidate")
        ids = [r["candidate_id"] for r in rows]
        pick = st.selectbox("candidate_id", ids)
        rec = next(r for r in records if r["candidate_id"] == pick)
        with st.expander("Full score breakdown", expanded=True):
            st.json({k: v for k, v in rec.items()}, expanded=2)
else:
    st.info("Upload a sample to begin. You can create one from the full pool with "
            "`python sandbox/make_sample.py --candidates ./candidates.jsonl "
            "--n 100 --out ./sample_100.jsonl`.")

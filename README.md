# Redrob Ranker — Intelligent Candidate Discovery & Ranking

A deterministic, fully explainable candidate ranker for the Redrob "Senior AI
Engineer" role. It streams 100,000 candidate profiles in a single pass, scores
each one against the job description using an evidence-first rule system,
filters out fabricated (honeypot) profiles with a calibrated integrity
detector, and emits a top-100 CSV where every row carries a specific,
fact-grounded reasoning string.

**No ML model. No embeddings. No network. No dependencies.** Pure Python
standard library, ~50–65 seconds for 100K candidates on a laptop-class CPU,
peak memory well under 1 GB (only the top-100 heap and the current line are
ever held).

---

## Reproduce

```bash
python rank.py --candidates ./candidates.jsonl --out ./submission.csv
```

That is the entire pipeline — no pre-computation, no model download, no
environment beyond Python ≥ 3.9. Gzipped input (`candidates.jsonl.gz`) is also
accepted. Add `--audit ./audit.json` to dump per-candidate score breakdowns,
matched evidence, and integrity notes for the top 100 (used for our own
verification, and handy for Stage 3/4 review).

Validated against the organizers' checker:

```
$ python validate_submission.py ./submission.csv
Submission is valid.
```

---

## Repository layout

```
redrob-ranker/
├── rank.py                    # CLI entry point: stream → score → heap top-100 → CSV
├── ranker/
│   ├── config.py              # Every JD-derived constant lives here (tiers, weights,
│   │                          #   concept ontology, anti-profile lists, location/notice maps)
│   ├── features.py            # Component scores: title, career evidence, trusted skills,
│   │                          #   YoE band, OSS, anti-profile multiplier, logistics, behavioral
│   ├── consistency.py         # Integrity / honeypot detector (impossible-profile checks)
│   ├── scoring.py             # Combines components into the final score + fact bank
│   └── reasoning.py           # Rank-aware, evidence-grounded reasoning generator
├── sandbox/
│   ├── app.py                 # Streamlit demo: upload ≤100 candidates, rank them live
│   └── make_sample.py         # Cut an N-candidate sample from the full pool
├── submission.csv             # Final top-100 submission
├── submission_metadata.yaml   # Filled portal metadata
├── requirements.txt           # Empty for the ranker; streamlit for the sandbox only
└── README.md
```

---

## How the score is built

```
final = core_fit × anti_profile × location × notice × behavioral × integrity
```

### 1. Core fit (weighted sum)

| Component | Weight | What it measures |
|---|---|---|
| **Career evidence** | 0.40 | Regex concept ontology over career *descriptions* — what the candidate actually did. Concept groups (weighted): core retrieval/ranking 3.0, vector infra 2.6, eval rigour (NDCG/MRR/A-B) 2.4, NLP depth 1.5, production ML 1.4, LLM layer 0.7. Per-job recency decay and a 0.65× discount inside services-industry jobs; diminishing returns via `1 − exp(−raw/6)`. |
| **Title tier** | 0.22 | The JD says title is decisive. Core ML/IR titles 1.0, adjacent engineering 0.55, CV/speech ML 0.5, general SWE 0.30. Past ML titles count at 0.7×. A non-tech *current* title caps the entire core at 0.18 — this single rule eliminates the ~5K keyword-stuffer profiles. |
| **Trusted skills** | 0.16 | Each JD skill is weighted by a trust factor: log-saturating endorsements + months used, corroborated (×0.6–1.1) by assessment scores. Stuffers average 2 endorsements / 11 months vs. 19 / 33 for real ML engineers, so untrusted keyword lists score near zero. |
| **YoE band** | 0.14 | Plateau at the JD's ideal 6–8 yrs (1.0), 5–9 yrs at 0.92, smooth slopes outside. |
| **OSS signal** | 0.08 | GitHub presence/activity (JD nice-to-have). |

### 2. Multipliers

- **Anti-profile** — the JD's explicit do-not-want list, applied as penalties:
  consulting-only career 0.45, pure-research 0.35, CV/speech-dominant with no
  IR 0.55, LangChain-only recent AI 0.55, title-hopper (median tenure ≤ 18 mo)
  0.75, architect-not-coding 0.70.
- **Location / notice** — Pune/Noida 1.0, Delhi NCR 0.92, Mumbai/Hyderabad
  0.90, other India 0.78 (+0.08 if open to relocation), abroad 0.30–0.42
  (case-by-case per JD, no visa sponsorship); notice ≤ 30 days preferred.
- **Behavioral** — activity recency, response rate, open-to-work,
  interview-completion, verification — floored at 0.45 so it down-weights
  ghost profiles without ever overriding strong technical fit.
- **Integrity** — see below.

### 3. Integrity detector (honeypot defense)

Honeypots are fabricated profiles; > 10 % of them in the top 100 means
disqualification. We **calibrated the detector against the pool itself**
instead of guessing: each check was tuned until "strong" signals fired at
roughly the expected honeypot base rate (~80 profiles) rather than on ambient
data noise.

**Strong signals (2.0 pts each — any one ⇒ score × 0.02, i.e. eliminated):**

- Claimed YoE contradicts the sum of the candidate's own job dates by > 3 yrs (fires on 47 profiles)
- A job's `duration_months` contradicts its own start/end dates by > 8 months (33)
- ≥ 2 "expert" skills with **zero** months of use (21)
- A job that starts **before the employer was founded** — e.g. "Sarvam AI, 2020"
  when Sarvam AI was founded in 2023; a 35-company founding-year table catches 93
  profiles, one of which had reached rank 5 before this check existed
- Reversed/future degree dates; > 1 yr of fully overlapping employment

**Weak signals (0.25–0.5 pts):** certifications predating the career, skill
durations exceeding career length, odd education gaps. These fire on tens of
thousands of profiles (real-world data noise), so alone they only mildly
dampen (×0.90); two together ×0.60.

Result: **zero** candidates in our final top 100 carry ≥ 1.0 anomaly points.

### 4. Reasoning generation

Scoring keeps a *fact bank* — every matched concept stores (company, quoted
description phrase, group). The generator then writes rank-aware text:

- ranks 1–15: confident, two concrete strengths with companies and quotes
- ranks 16–55: positive with an honest caveat
- ranks 56–100: hedged, leads with the strength but names the concern
  (inconsistency, short tenures, thin depth, notice period…)

Four deterministic phrasing variants keyed on `candidate_id` guarantee
variation; all 100 strings are unique, specific, and contain no claim that
isn't in the underlying profile.

---

## Why rules instead of embeddings or an LLM?

1. **The constraints reward it** — 5 min CPU, no network, reproducible. A
   streaming rule system finishes in under a minute with bit-identical output.
2. **The traps demand explainability** — keyword stuffers, fabricated
   profiles, and the do-not-want list are *adversarial*. Semantic similarity
   actively helps stuffers; explicit trust-weighting and integrity math defeat
   them, and we can show exactly why any candidate ranked where they did.
3. **Stage 4/5 are about defensibility** — every number in `audit.json` traces
   to a line of config that traces to a line of the JD.

---

## Sandbox

A hosted Streamlit demo runs the identical ranking code on a small sample:

```bash
# create a 100-candidate sample from the full pool
python sandbox/make_sample.py --candidates ./candidates.jsonl --n 100 --out ./sample_100.jsonl

# run the UI locally
pip install streamlit
streamlit run sandbox/app.py
```

Upload a `.jsonl` of ≤ 100 candidates (or use the bundled sample) and the app
ranks them end-to-end with the same `ranker/` package, showing scores,
reasoning, and the audit breakdown per candidate.

---

## Performance

| Metric | Value |
|---|---|
| Wall clock, 100K candidates | ~50–65 s (limit: 300 s) |
| Peak RAM | < 1 GB (limit: 16 GB) |
| Dependencies | none (stdlib only) |
| Network / LLM calls during ranking | none |
| Honeypots (≥ 1.0 anomaly pts) in top 100 | 0 |

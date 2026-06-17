"""
Per-candidate feature extraction.

Returns both numeric component scores and the *evidence facts* behind them
(which concepts matched, at which employers, which trusted skills, which
behavioral values), so the reasoning column can be generated strictly from
verified profile content -- never hallucinated.
"""

import math
import re
import statistics
from datetime import datetime

from . import config as C

# Pre-compile the ontology once. Each group's patterns are fused into a
# single alternation so a job description is scanned by ~8 compiled regexes
# instead of ~85 individual ones (10x throughput on the 100K pool).
_CONCEPTS = {
    group: (spec["weight"],
            re.compile("|".join(f"(?:{p})" for p in spec["patterns"])))
    for group, spec in C.CONCEPT_GROUPS.items()
}
_CV_SPEECH = re.compile("|".join(f"(?:{p})" for p in C.CV_SPEECH_PATTERNS))
_RESEARCH = re.compile("|".join(f"(?:{p})" for p in C.RESEARCH_PATTERNS))

_CONCEPT_LABELS = {
    "core_ir": "retrieval/ranking/recsys",
    "vector_infra": "embeddings & vector search infrastructure",
    "eval_rigour": "ranking evaluation (A/B, NDCG-style metrics)",
    "prod_ml": "production ML engineering",
    "nlp_depth": "NLP fundamentals",
    "llm_layer": "LLM/RAG work",
}

_PROF_W = {"beginner": 0.25, "intermediate": 0.55, "advanced": 0.85, "expert": 1.0}


def _parse_date(d):
    if not d:
        return None
    try:
        return datetime.strptime(d[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Component: title prior
# ---------------------------------------------------------------------------
def title_score(profile, jobs):
    cur = (profile.get("current_title") or "").lower()

    def tier_of(t):
        for _, (pats, score) in C.TITLE_TIERS.items():
            if any(p in t for p in pats):
                return score
        if any(p in t for p in C.NON_TECH_TITLE_PATTERNS):
            return 0.0
        return 0.12  # unrecognised technical-ish title

    cur_score = tier_of(cur)
    # Past ML titles count too (e.g. an ML engineer now titled "Senior SWE"),
    # but at a discount and only the best one.
    past = 0.0
    for j in jobs:
        if j.get("is_current"):
            continue
        past = max(past, 0.7 * tier_of((j.get("title") or "").lower()))
    nontech_now = any(p in cur for p in C.NON_TECH_TITLE_PATTERNS)
    if nontech_now:
        # JD: a Marketing Manager with perfect AI skills is not a fit.
        return min(0.10, past * 0.2), True
    return max(cur_score, past), False


# ---------------------------------------------------------------------------
# Component: career-description evidence (the core of the ranker)
# ---------------------------------------------------------------------------
def evidence_score(jobs):
    """Concept-ontology scan over what the candidate actually *did*.

    Per-job multipliers: recency (current job counts most) and employer type
    (work delivered inside pure IT-services shops is discounted, mirroring
    the JD's product-company preference).  Within a group, repeated mentions
    saturate (sqrt) so nobody wins by repeating a phrase.
    """
    group_hits = {g: 0.0 for g in _CONCEPTS}
    fact_bank = []      # (weighted_value, concept_label, company, snippet_kw)
    cv_hits, ir_like_hits = 0, 0
    research_hits = 0
    prod_company_evidence = False

    n = len(jobs)
    for idx, j in enumerate(jobs):
        desc = (j.get("description") or "").lower()
        if not desc:
            continue
        recency = 1.0 if j.get("is_current") else max(0.45, 0.9 - 0.12 * idx)
        industry = (j.get("industry") or "").lower()
        services = industry in C.SERVICES_INDUSTRIES
        emp_mult = 0.65 if services else 1.0

        for group, (w, rx) in _CONCEPTS.items():
            matched = {m.group(0) for m in rx.finditer(desc)}
            hits = len(matched)
            if hits:
                first_kw = sorted(matched, key=len, reverse=True)[0]
                val = w * math.sqrt(hits) * recency * emp_mult
                group_hits[group] += val
                fact_bank.append((val, group, j.get("company") or "", first_kw))
                if group in ("core_ir", "vector_infra", "eval_rigour"):
                    ir_like_hits += hits
                    if not services:
                        prod_company_evidence = True

        cv_hits += len({m.group(0) for m in _CV_SPEECH.finditer(desc)})
        research_hits += len({m.group(0) for m in _RESEARCH.finditer(desc)})

    raw = sum(group_hits.values())
    # LLM-only careers cap low; depth in IR/vector/eval is what saturates high.
    score = 1.0 - math.exp(-raw / 6.0)

    fact_bank.sort(reverse=True, key=lambda t: t[0])
    return {
        "score": score,
        "raw": raw,
        "groups": group_hits,
        "facts": fact_bank[:4],
        "cv_hits": cv_hits,
        "ir_hits": ir_like_hits,
        "research_hits": research_hits,
        "prod_company_evidence": prod_company_evidence,
    }


# ---------------------------------------------------------------------------
# Component: trust-weighted skills
# ---------------------------------------------------------------------------
def skills_score(skills, assessments):
    """A listed skill earns credit only in proportion to its credibility.

    Credibility = endorsements (log-saturating) + months of use + Redrob
    assessment score when available.  On this pool, keyword-stuffers' AI
    skills average ~2 endorsements / 11 months vs ~19 / 33 for real ML
    engineers, so this multiplier alone collapses lazy stuffing.
    """
    total = 0.0
    trusted = []   # (value, name, endorsements, months)
    for s in skills:
        name = (s.get("name") or "").lower()
        w = 0.0
        for frag, fw in C.JD_SKILLS.items():
            if frag in name:
                w = max(w, fw)
        if w == 0.0:
            continue
        endo = int(s.get("endorsements") or 0)
        months = int(s.get("duration_months") or 0)
        prof = _PROF_W.get(s.get("proficiency"), 0.4)

        trust = 0.5 * min(1.0, math.log1p(endo) / math.log1p(20)) \
              + 0.5 * min(1.0, months / 30.0)
        # Corroboration / contradiction from platform assessments
        a = assessments.get(s.get("name"))
        if a is not None:
            trust *= 0.6 + 0.5 * (a / 100.0)     # 0.6x at score 0, 1.1x at 100
        val = w * prof * trust
        total += val
        if val > 0.25:
            trusted.append((val, s.get("name"), endo, months))
    trusted.sort(reverse=True)
    return {
        "score": 1.0 - math.exp(-total / 3.5),
        "trusted": trusted[:4],
    }


# ---------------------------------------------------------------------------
# Component: experience-band fit
# ---------------------------------------------------------------------------
def yoe_score(yoe):
    if C.YOE_IDEAL_LOW <= yoe <= C.YOE_IDEAL_HIGH:
        return 1.0
    if C.YOE_BAND_LOW <= yoe <= C.YOE_BAND_HIGH:
        return 0.92
    if yoe < C.YOE_BAND_LOW:
        if yoe < C.YOE_HARD_LOW:
            return max(0.05, 0.15 * yoe / C.YOE_HARD_LOW)
        return 0.55 + 0.37 * (yoe - C.YOE_HARD_LOW) / (C.YOE_BAND_LOW - C.YOE_HARD_LOW)
    # above band
    if yoe > C.YOE_HARD_HIGH:
        return 0.40
    return 0.92 - 0.32 * (yoe - C.YOE_BAND_HIGH) / (C.YOE_HARD_HIGH - C.YOE_BAND_HIGH)


# ---------------------------------------------------------------------------
# Component: open-source / external validation
# ---------------------------------------------------------------------------
def oss_score(signals):
    g = signals.get("github_activity_score", -1)
    if g is None or g < 0:
        return 0.25          # no GitHub linked: neutral-low, not fatal
    return 0.25 + 0.75 * min(1.0, g / 80.0)


# ---------------------------------------------------------------------------
# Anti-profile multipliers (the JD's "things we explicitly do NOT want")
# ---------------------------------------------------------------------------
def antiprofile_multiplier(profile, jobs, ev, yoe):
    mult = 1.0
    flags = []

    # 1. consulting-firm-only career
    def services_job(j):
        comp = (j.get("company") or "").lower()
        ind = (j.get("industry") or "").lower()
        return ind in C.SERVICES_INDUSTRIES or any(c in comp for c in C.CONSULTING_COMPANIES)
    if jobs and all(services_job(j) for j in jobs) and yoe >= 3:
        mult *= 0.45
        flags.append("entire career at IT-services/consulting firms")

    # 2. pure-research career
    def research_job(j):
        comp = (j.get("company") or "").lower()
        ind = (j.get("industry") or "").lower()
        return ("research" in ind or "academia" in ind
                or any(p in comp for p in C.RESEARCH_COMPANY_PATTERNS))
    if jobs and all(research_job(j) for j in jobs):
        mult *= 0.35
        flags.append("research-only career, no production deployment")
    elif ev["research_hits"] >= 3 and not ev["prod_company_evidence"]:
        mult *= 0.7
        flags.append("strongly research-leaning history")

    # 3. CV/speech/robotics-dominant without NLP/IR counterweight
    if ev["cv_hits"] >= 2 and ev["ir_hits"] == 0 and ev["groups"]["nlp_depth"] == 0:
        mult *= 0.55
        flags.append("primarily vision/speech background without NLP/IR exposure")

    # 4. recent-LLM-only "AI experience"
    llm_only = (ev["groups"]["llm_layer"] > 0
                and ev["groups"]["core_ir"] == 0
                and ev["groups"]["vector_infra"] == 0
                and ev["groups"]["nlp_depth"] == 0
                and ev["groups"]["eval_rigour"] == 0)
    if llm_only and yoe < 4:
        mult *= 0.55
        flags.append("AI exposure limited to recent LLM-API projects")

    # 5. title-chaser / job hopper
    if len(jobs) >= 4:
        tenures = [int(j.get("duration_months") or 0) for j in jobs if j.get("duration_months")]
        if tenures and statistics.median(tenures) <= 18:
            mult *= 0.75
            flags.append(f"median tenure {statistics.median(tenures):.0f} months across {len(jobs)} roles")

    # 6. moved out of hands-on coding
    cur = (profile.get("current_title") or "").lower()
    if any(p in cur for p in C.NON_CODING_TITLE_PATTERNS):
        mult *= 0.70
        flags.append("current role looks non-hands-on (this role writes code)")

    return mult, flags


# ---------------------------------------------------------------------------
# Logistics and behavioral multipliers
# ---------------------------------------------------------------------------
def logistics(profile, signals):
    loc = (profile.get("location") or "").lower()
    country = (profile.get("country") or "").lower()
    relocate = bool(signals.get("willing_to_relocate"))

    if country == "india":
        score = None
        for city, s in C.LOCATION_SCORES.items():
            if city in loc:
                score = s
                break
        if score is None:
            score = C.OTHER_INDIA_SCORE + (C.OTHER_INDIA_RELOCATE_BONUS if relocate else 0.0)
        loc_score = score
    else:
        loc_score = C.ABROAD_RELOCATE_SCORE if relocate else C.ABROAD_SCORE

    nd = int(signals.get("notice_period_days") or 0)
    return loc_score, C.notice_score(nd), nd


def behavioral(signals):
    """Availability multiplier in [BEHAVIORAL_FLOOR, ~1.0].

    The JD: 'a perfect-on-paper candidate who hasn't logged in for 6 months
    and has a 5% recruiter response rate is, for hiring purposes, not
    actually available. Down-weight them appropriately.'
    """
    notes = []
    la = _parse_date(signals.get("last_active_date"))
    days = (C.REFERENCE_DATE - la).days if la else 999

    if days <= 14:
        act = 1.00
    elif days <= 45:
        act = 0.95
    elif days <= 90:
        act = 0.85
    elif days <= 180:
        act = 0.70
        notes.append(f"inactive for ~{days // 30} months")
    else:
        act = 0.55
        notes.append(f"inactive for ~{days // 30} months")

    rr = float(signals.get("recruiter_response_rate") or 0.0)
    if rr >= 0.7:
        resp = 1.00
    elif rr >= 0.4:
        resp = 0.92
    elif rr >= 0.2:
        resp = 0.80
        notes.append(f"low recruiter response rate ({rr:.0%})")
    else:
        resp = 0.65
        notes.append(f"recruiter response rate only {rr:.0%}")

    otw = 1.0 if signals.get("open_to_work_flag") else 0.90
    icr = float(signals.get("interview_completion_rate") or 0.0)
    icr_m = 1.0 if icr >= 0.6 else 0.88
    if icr < 0.5 and icr > 0:
        notes.append(f"completes only {icr:.0%} of scheduled interviews")
    ver = 1.0 if (signals.get("verified_email") or signals.get("verified_phone")) else 0.93

    mult = max(C.BEHAVIORAL_FLOOR, act * resp * otw * icr_m * ver)
    return mult, days, rr, notes

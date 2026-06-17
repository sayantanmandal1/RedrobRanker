"""
Composite scoring: combine components into a single fit score.

  core      = weighted sum of (evidence, title, skills, yoe-fit, oss)
  score     = core
              x anti-profile multiplier   (JD's explicit do-not-wants)
              x location x notice         (logistics)
              x behavioral multiplier     (actual availability)
              x integrity multiplier      (honeypot collapse)

Multiplicative composition is deliberate: a candidate must be acceptable on
*every* axis. Averaging would let a perfect skills list paper over being a
honeypot, unreachable, or a Marketing Manager -- exactly the traps in this
dataset.
"""

from . import config as C
from . import features as F
from .consistency import integrity_check


def score_candidate(cand: dict) -> dict:
    profile = cand.get("profile", {}) or {}
    jobs = cand.get("career_history", []) or []
    skills = cand.get("skills", []) or []
    signals = cand.get("redrob_signals", {}) or {}
    yoe = float(profile.get("years_of_experience") or 0.0)

    t_score, nontech = F.title_score(profile, jobs)
    ev = F.evidence_score(jobs)
    sk = F.skills_score(skills, signals.get("skill_assessment_scores") or {})
    y_score = F.yoe_score(yoe)
    o_score = F.oss_score(signals)

    w = C.CORE_WEIGHTS
    core = (w["evidence"] * ev["score"]
            + w["title"] * t_score
            + w["skills"] * sk["score"]
            + w["yoe"] * y_score
            + w["oss"] * o_score)

    anti_mult, anti_flags = F.antiprofile_multiplier(profile, jobs, ev, yoe)
    loc_score, ntc_score, notice_days = F.logistics(profile, signals)
    beh_mult, inactive_days, resp_rate, beh_notes = F.behavioral(signals)

    anomaly_pts, anomaly_notes = integrity_check(cand)
    if anomaly_pts >= 2.0:
        integ_mult = 0.02      # collapse: internally impossible profile
    elif anomaly_pts >= 1.0:
        integ_mult = 0.60      # multiple soft anomalies: strong caution
    elif anomaly_pts >= 0.5:
        integ_mult = 0.90      # single soft anomaly: mild caution
    else:
        integ_mult = 1.0

    # Hard guard on the JD's own example: non-tech title never outranks
    # genuine engineers no matter what the skills list says.
    if nontech:
        core = min(core, 0.18)

    score = core * anti_mult * loc_score * ntc_score * beh_mult * integ_mult

    return {
        "candidate_id": cand.get("candidate_id"),
        "score": score,
        "core": core,
        "components": {
            "evidence": ev["score"], "title": t_score, "skills": sk["score"],
            "yoe_fit": y_score, "oss": o_score,
        },
        "multipliers": {
            "anti": anti_mult, "location": loc_score, "notice": ntc_score,
            "behavioral": beh_mult, "integrity": integ_mult,
        },
        # fact bank for reasoning generation (verified profile content only)
        "facts": {
            "name": profile.get("anonymized_name"),
            "title": profile.get("current_title"),
            "company": profile.get("current_company"),
            "industry": profile.get("current_industry"),
            "yoe": yoe,
            "location": profile.get("location"),
            "country": profile.get("country"),
            "evidence_facts": ev["facts"],
            "evidence_groups": ev["groups"],
            "trusted_skills": sk["trusted"],
            "anti_flags": anti_flags,
            "beh_notes": beh_notes,
            "anomaly_notes": anomaly_notes,
            "notice_days": notice_days,
            "inactive_days": inactive_days,
            "response_rate": resp_rate,
            "open_to_work": bool(signals.get("open_to_work_flag")),
            "relocate": bool(signals.get("willing_to_relocate")),
            "github": signals.get("github_activity_score", -1),
        },
    }

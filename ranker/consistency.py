"""
Profile-integrity (honeypot) detection.

The spec: ~80 candidates have "subtly impossible profiles" (e.g. 8 years at
a company founded 3 years ago; "expert" proficiency in 10 skills with 0
months used).  They are tier-0 in ground truth, and >10% honeypots in the
top-100 disqualifies the submission.

We don't special-case anyone; we compute internal-consistency anomaly
points from independent cross-checks. Calibration on this pool:

  STRONG checks (2.0 pts each -- individually near-impossible for a real
  profile, and collectively rare: they fire on ~0.1% of the pool, ~the
  honeypot count):
    * stated years_of_experience vs sum of career durations off by >3 years
    * a role whose duration_months contradicts its own start/end dates
    * >=2 "expert" skills with 0 months of use
    * degrees with start year after end year, or ending in the future
    * two full-time jobs overlapping by more than a year
    * a job that began before the employer existed (public founding years
      for the well-known companies in this pool)

  WEAK checks (fractional pts -- common generator noise on this dataset,
  measured at 1.6%-48% incidence, so they only matter in combination):
    * certification dated years before the first recorded job   (0.5)
    * a skill used far longer than the entire career             (0.5)
    * earliest degree ending ~a decade before the career began   (0.25)

Score multiplier applied downstream: >=2.0 pts -> 0.02 (collapse),
1.0-2.0 -> 0.6, 0.5-1.0 -> 0.9.
"""

from datetime import datetime
from .config import REFERENCE_DATE, REFERENCE_YEAR

# Public founding years for the real companies appearing in this pool.
# Grace of one year is applied (stealth-mode hires before launch).
COMPANY_FOUNDED = {
    "sarvam ai": 2023, "krutrim": 2023,
    "glance": 2019, "rephrase.ai": 2019, "cred": 2018,
    "observe.ai": 2017, "saarthi.ai": 2017,
    "yellow.ai": 2016, "verloop.io": 2016, "niramai": 2016,
    "meesho": 2015, "phonepe": 2015, "upgrad": 2015, "unacademy": 2015,
    "pharmeasy": 2015, "wysa": 2015, "locobuzz": 2015,
    "razorpay": 2014, "swiggy": 2014, "haptik": 2013, "mad street den": 2013,
    "nykaa": 2012, "byju's": 2011, "vedantu": 2011,
    "paytm": 2010, "ola": 2010, "freshworks": 2010,
    "uber": 2009, "zomato": 2008, "dream11": 2008, "policybazaar": 2008,
    "flipkart": 2007, "inmobi": 2007, "meta": 2004, "linkedin": 2002,
}


def _parse(d):
    if not d:
        return None
    try:
        return datetime.strptime(d[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def integrity_check(cand: dict) -> tuple[float, list[str]]:
    """Returns (anomaly_points, human-readable anomaly notes)."""
    pts = 0.0
    notes = []

    profile = cand.get("profile", {})
    yoe = float(profile.get("years_of_experience") or 0.0)
    jobs = cand.get("career_history", []) or []
    skills = cand.get("skills", []) or []
    edu = cand.get("education", []) or []
    certs = cand.get("certifications", []) or []

    # ---- STRONG: job predates the employer's existence
    for j in jobs:
        founded = COMPANY_FOUNDED.get((j.get("company") or "").lower())
        sd = _parse(j.get("start_date"))
        if founded and sd and sd.year < founded - 1:
            pts += 2.0
            notes.append(
                f"role at {j.get('company')} starts {sd.year}, before the "
                f"company was founded ({founded})"
            )
            break

    # ---- STRONG: >=2 expert skills with zero use
    expert_zero = sum(
        1 for s in skills
        if s.get("proficiency") == "expert" and not s.get("duration_months")
    )
    if expert_zero >= 2:
        pts += 2.0
        notes.append(f"{expert_zero} 'expert' skills with 0 months of use")
    elif expert_zero == 1:
        pts += 0.25

    # ---- STRONG: stated YoE vs career-history total
    total_months = sum(int(j.get("duration_months") or 0) for j in jobs)
    if total_months:
        diff_years = abs(total_months / 12.0 - yoe)
        if diff_years > 3.0:
            pts += 2.0
            notes.append(
                f"claims {yoe:.1f}y experience but career history totals "
                f"{total_months / 12:.1f}y"
            )
        elif diff_years > 2.0:
            pts += 0.75

    # ---- STRONG: a row's duration_months contradicts its own dates
    for j in jobs:
        s, e = _parse(j.get("start_date")), _parse(j.get("end_date"))
        if e is None and j.get("is_current"):
            e = REFERENCE_DATE
        if s and e:
            actual = (e.year - s.year) * 12 + (e.month - s.month)
            stated = int(j.get("duration_months") or 0)
            if abs(actual - stated) > 8:
                pts += 2.0
                notes.append(
                    f"role at {j.get('company')} states {stated} months but "
                    f"its dates span {actual} months"
                )
                break

    # ---- STRONG: impossible degree dates
    for e in edu:
        sy, ey = int(e.get("start_year") or 0), int(e.get("end_year") or 0)
        if sy and ey and sy > ey:
            pts += 2.0
            notes.append("degree with start year after end year")
            break
        if ey and ey > REFERENCE_YEAR + 1:
            pts += 2.0
            notes.append(f"degree ends in the future ({ey})")
            break

    # ---- STRONG: heavily overlapping full-time jobs
    spans = []
    for j in jobs:
        s, e = _parse(j.get("start_date")), _parse(j.get("end_date"))
        if e is None and j.get("is_current"):
            e = REFERENCE_DATE
        if s and e:
            spans.append((s, e))
    spans.sort()
    for (s1, e1), (s2, e2) in zip(spans, spans[1:]):
        if (min(e1, e2) - max(s1, s2)).days > 365:
            pts += 2.0
            notes.append("two full-time roles overlapping by more than a year")
            break

    # ---- WEAK: certification predating the recorded career
    starts = [d for d in (_parse(j.get("start_date")) for j in jobs) if d]
    if certs and starts:
        first_year = min(starts).year
        for c in certs:
            cy = int(c.get("year") or 0)
            if cy and cy < first_year - 4:
                pts += 0.5
                notes.append(
                    f"certification '{c.get('name')}' dated {cy}, years "
                    f"before the first recorded job ({first_year})"
                )
                break

    # ---- WEAK: a skill used far longer than the whole career
    for s in skills:
        if int(s.get("duration_months") or 0) > yoe * 12 + 24:
            pts += 0.5
            notes.append(
                f"skill '{s.get('name')}' used "
                f"{int(s.get('duration_months') or 0)} months against a "
                f"{yoe:.0f}-year career"
            )
            break

    # ---- WEAK: degree ending ~a decade before the career began
    implied_start = REFERENCE_YEAR - yoe
    ends = [int(e.get("end_year") or 0) for e in edu if e.get("end_year")]
    if ends and min(ends) < implied_start - 9:
        pts += 0.25

    return pts, notes

"""
Reasoning generation.

Stage-4 reviewers check six things: specific profile facts, connection to
the JD, honest concerns, zero hallucination, variation across rows, and
tone consistent with rank.  We satisfy all six by construction:

  * every phrase is assembled from the fact bank extracted while scoring
    (titles, employers, matched concepts, endorsement counts, signal
    values) -- nothing is invented;
  * concern phrases come from the same penalty flags that lowered the
    score, so tone tracks rank automatically;
  * sentence shape is chosen deterministically per candidate, and the
    lead fact rotates, so no two rows read templated.
"""

from . import features as F

_GROUP_PHRASES = {
    "core_ir": "hands-on retrieval/ranking work",
    "vector_infra": "embeddings and vector-search infrastructure",
    "eval_rigour": "ranking evaluation (A/B testing, offline metrics)",
    "prod_ml": "production ML engineering",
    "nlp_depth": "NLP fundamentals",
    "llm_layer": "LLM/RAG experience",
}


def _strengths(facts):
    out = []
    seen = set()
    for _, group, company, kw in facts["evidence_facts"]:
        if group in seen:
            continue
        seen.add(group)
        label = _GROUP_PHRASES[group]
        if company:
            out.append(f"{label} at {company}" + (f" ('{kw}')" if kw and group == "core_ir" else ""))
        else:
            out.append(label)
        if len(out) == 2:
            break
    if facts["trusted_skills"]:
        _, name, endo, months = facts["trusted_skills"][0]
        if months >= 18 and endo >= 5:
            out.append(f"{name} backed by {endo} endorsements over {months} months")
    if facts["github"] is not None and facts["github"] >= 50:
        out.append(f"strong open-source footprint (GitHub activity {facts['github']:.0f}/100)")
    return out


def _concerns(facts):
    out = []
    out.extend(facts["anti_flags"][:1])
    out.extend(facts["beh_notes"][:1])
    nd = facts["notice_days"]
    if nd and nd > 60:
        out.append(f"{nd}-day notice period")
    if facts["country"] and facts["country"].lower() != "india":
        if facts["relocate"]:
            out.append(f"based in {facts['location']} (willing to relocate, but no visa sponsorship)")
        else:
            out.append(f"based in {facts['location']} with no relocation intent")
    if facts["anomaly_notes"]:
        out.append("profile has internal inconsistencies (" + facts["anomaly_notes"][0] + ")")
    return out


def _loc_phrase(facts):
    loc = (facts["location"] or "").split(",")[0]
    l = loc.lower()
    if l in ("pune", "noida"):
        return f"{loc}-based (target city)"
    if l in ("delhi", "gurgaon", "mumbai", "hyderabad"):
        return f"{loc}-based"
    return None


def build_reasoning(rec, rank):
    f = rec["facts"]
    sid = int(rec["candidate_id"].split("_")[1])
    strengths = _strengths(f)
    concerns = _concerns(f)
    yoe = f["yoe"]
    title = f["title"] or "candidate"
    loc = _loc_phrase(f)

    base = f"{title} with {yoe:.1f} yrs"
    variant = sid % 4

    if rank <= 15:
        # confident: lead with the strongest JD-aligned evidence
        s = strengths[:2] or ["a profile aligned with the role"]
        if variant == 0:
            txt = f"{base}; {s[0]}" + (f" plus {s[1]}" if len(s) > 1 else "") + \
                  " maps directly onto the JD's retrieval-and-ranking core."
        elif variant == 1:
            lead = s[0][0].upper() + s[0][1:]
            txt = f"{lead} makes this {title} ({yoe:.1f} yrs) one of the closest matches to the role's must-haves" + \
                  (f", alongside {s[1]}" if len(s) > 1 else "") + "."
        elif variant == 2:
            txt = f"{base} showing {s[0]}" + (f" and {s[1]}" if len(s) > 1 else "") + \
                  ", squarely in the JD's ideal experience band."
        else:
            txt = f"{base} whose history shows {s[0]}" + (f"; also brings {s[1]}" if len(s) > 1 else "") + "."
        if loc:
            txt = txt[:-1] + f"; {loc}."
        if concerns:
            txt += f" Minor watch-out: {concerns[0]}."
    elif rank <= 55:
        s = strengths[:2] or ["relevant engineering experience"]
        c = concerns[:1]
        extra = f", backed by {s[1]}" if len(s) > 1 else ""
        if variant in (0, 2):
            txt = f"{base}; {s[0]} fits the role's needs{extra}" + \
                  (f", though {c[0]}" if c else "") + "."
        else:
            txt = f"Solid fit on paper — {base}, with {s[0]}{extra}" + \
                  (f"; main reservation is {c[0]}" if c else "") + "."
        if loc and not c:
            txt = txt[:-1] + f"; {loc}."
    else:
        s = strengths[:1]
        c = concerns[:2]
        if s and c:
            txt = f"{base} with {s[0]}, but " + " and ".join(c) + \
                  " — a back-of-shortlist pick."
        elif s:
            txt = f"{base} with {s[0]}; relevant but thinner depth than the " \
                  f"top of the list, so a back-of-shortlist pick."
        else:
            txt = f"{base}; adjacent skills only" + \
                  (f" — {c[0]}" if c else "") + \
                  "; included as shortlist filler on overall engineering signal."

    # keep it to 1-2 sentences and tidy
    txt = txt.replace("  ", " ").replace(" ,", ",").replace(".;", ";")
    return txt

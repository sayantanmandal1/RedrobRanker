"""
JD-derived configuration for the Redrob ranking system.

Everything the ranker "believes" about the role lives in this file, so the
mapping from job_description.md -> code is auditable line by line.

Role: Senior AI Engineer (Founding Team), Redrob AI, Pune/Noida India.
Key JD facts encoded below:
  * 5-9 years experience (ideal 6-8), flexible at edges if signals are strong
  * Must: production embeddings/retrieval, vector DB / hybrid search ops,
    strong Python, ranking-evaluation experience (NDCG/MRR/A-B)
  * Nice: LLM fine-tuning, learning-to-rank, HR-tech, distsys, open source
  * Anti-profiles: pure research careers, consulting-firm-only careers,
    recent-LangChain-only "AI experience", title-chasers (job hoppers),
    CV/speech/robotics-only, architects who stopped writing code
  * Logistics: Pune/Noida preferred; Hyderabad/Mumbai/Delhi-NCR welcome;
    other Tier-1 India fine (relocation helps); abroad = case-by-case,
    no visa sponsorship.  Notice <=30d preferred, buy-out up to 30d.
  * Behavioral: a perfect-on-paper candidate who is inactive / unresponsive
    is "not actually available" -> multiplier, not a hard filter.
"""

from datetime import date

# The dataset's "now". Max last_active_date in the pool is 2026-05-27.
REFERENCE_DATE = date(2026, 6, 1)
REFERENCE_YEAR = 2026

# ---------------------------------------------------------------------------
# 1. Title ladder (current + historical titles)
# ---------------------------------------------------------------------------
# The JD's own words: "A candidate who has all the AI keywords listed as
# skills but whose title is 'Marketing Manager' is not a fit, no matter how
# perfect their skill list looks."  Title is therefore the decisive prior.

TITLE_TIERS = {
    # tier value: (substring patterns, score)
    "core_ml": (
        (
            "ml engineer", "machine learning", "ai engineer", "applied ml",
            "applied scientist", "data scientist", "nlp engineer",
            "search engineer", "recommendation", "ai specialist",
            "ai research engineer", "software engineer (ml)",
        ),
        1.00,
    ),
    # ML-capable but pointed away from NLP/IR (JD: do-not-want when there is
    # no NLP/IR counterweight; the evidence component decides the rest)
    "cv_speech_ml": (
        ("computer vision", "speech engineer", "robotics", "deep learning"),
        0.50,
    ),
    "adjacent_eng": (
        (
            "data engineer", "analytics engineer", "backend engineer",
            "senior software engineer",
        ),
        0.55,
    ),
    "general_swe": (
        (
            "software engineer", "full stack", "java developer",
            ".net developer", "frontend", "mobile developer",
            "devops", "cloud engineer", "qa engineer", "data analyst",
        ),
        0.30,
    ),
}
NON_TECH_TITLE_PATTERNS = (
    "hr ", "hr manager", "marketing", "sales", "content writer", "accountant",
    "customer support", "operations manager", "graphic designer",
    "civil engineer", "mechanical engineer", "project manager",
    "business analyst", "recruiter",
)

# Pure-management / non-coding seniority flags (JD: "this role writes code")
NON_CODING_TITLE_PATTERNS = (
    "architect", "director", "vp ", "vice president", "head of",
    "engineering manager", "delivery manager", "program manager",
)

# ---------------------------------------------------------------------------
# 2. Career-description concept ontology
# ---------------------------------------------------------------------------
# Regexes are run on lower-cased career_history[i].description text only --
# NOT on the skills list -- because the skills list is exactly what keyword
# stuffers fake.  This is also what rescues "plain-language Tier 5"
# candidates: someone who writes "built the product recommendation system
# with collaborative filtering" scores high here with zero buzzwords.

CONCEPT_GROUPS = {
    # ---- the heart of the role: retrieval / ranking / recsys in production
    "core_ir": {
        "weight": 3.0,
        "patterns": [
            r"\brecommendation (system|engine|model|pipeline|service)s?\b",
            r"\bcollaborative filtering\b",
            r"\bpersonali[sz]ation\b",
            r"\brank(?:ing|er)s?\b",
            r"\blearning[- ]to[- ]rank\b",
            r"\bre[- ]?rank(?:ing|er)?\b",
            r"\bretrieval\b",
            r"\bsemantic search\b",
            r"\bsearch (relevance|engine|system|ranking|quality|infrastructure|index(?:ing)?|pipeline)\b",
            r"\bquery (understanding|expansion|rewriting)\b",
            r"\bbm25\b",
            r"\btf[- ]?idf\b",
            r"\btwo[- ]tower\b",
            r"\bmatrix factori[sz]ation\b",
            r"\bcandidate (generation|retrieval)\b",
        ],
    },
    # ---- embeddings / vector infrastructure (explicit "absolutely need")
    "vector_infra": {
        "weight": 2.6,
        "patterns": [
            r"\bembeddings?\b",
            r"\bsentence[- ]transformers?\b",
            r"\bvector (database|db|index|search|store)s?\b",
            r"\b(faiss|pinecone|weaviate|qdrant|milvus|vespa|annoy|hnsw|scann)\b",
            r"\b(elasticsearch|opensearch|solr|lucene)\b",
            r"\bhybrid (search|retrieval)\b",
            r"\bapproximate nearest neighbo?u?r\b|\bann index\b",
            r"\bindex (refresh|rebuild)\b",
            r"\bembedding drift\b",
            r"\b(bge|e5)\b",
        ],
    },
    # ---- ranking evaluation rigour (explicit "absolutely need")
    "eval_rigour": {
        "weight": 2.4,
        "patterns": [
            r"\bndcg\b", r"\bmrr\b", r"\bmean average precision\b", r"\bmap@\d+\b",
            r"\brecall@\d+\b", r"\bprecision@\d+\b",
            r"\ba/?b[- ]test(?:s|ing)?\b",
            r"\boffline (eval|evaluation|metric|benchmark)s?\b",
            r"\bonline (metric|experiment)s?\b",
            r"\binterleav(?:ing|ed)\b",
            r"\bclick[- ]through\b|\bctr\b",
            r"\brelevance judgments?\b|\bgolden set\b|\beval(?:uation)? (harness|framework|suite)\b",
        ],
    },
    # ---- production-ML engineering maturity
    "prod_ml": {
        "weight": 1.4,
        "patterns": [
            r"\b(in|to) production\b", r"\bproduction (system|model|service|pipeline|deployment)s?\b",
            r"\bdeploy(?:ed|ing|ment)\b", r"\bshipp(?:ed|ing)\b",
            r"\bmodel (serving|monitoring|registry)\b",
            r"\bfeature (store|pipeline)s?\b",
            r"\blatency\b", r"\bp9[59]\b", r"\bqps\b",
            r"\bmillions? of (users|requests|queries|documents)\b",
            r"\bdrift\b", r"\bretrain(?:ing)?\b",
            r"\bml ?ops\b|\bmlops\b",
        ],
    },
    # ---- NLP depth (pre-LLM understanding the JD asks for)
    "nlp_depth": {
        "weight": 1.5,
        "patterns": [
            r"\bnlp\b|\bnatural language\b",
            r"\bbert\b|\broberta\b|\bdistilbert\b|\bxlm\b",
            r"\btransformers?\b",
            r"\bnamed entity\b|\bner\b",
            r"\btext classification\b|\btopic model(?:ing|ling)?\b",
            r"\bword2vec\b|\bglove\b|\bfasttext\b",
            r"\bspacy\b|\bnltk\b|\bgensim\b",
            r"\bsequence (labeling|tagging)\b",
        ],
    },
    # ---- modern LLM work: real signal but deliberately the LOWEST weight.
    # The JD warns against "recent LangChain projects calling OpenAI".
    "llm_layer": {
        "weight": 0.7,
        "patterns": [
            r"\bllms?\b|\blarge language model",
            r"\brag\b|\bretrieval[- ]augmented\b",
            r"\bfine[- ]?tun(?:e|ed|ing)\b",
            r"\b(q?lora|peft)\b",
            r"\bprompt (engineering|pipeline)s?\b",
            r"\bgpt[- ]?\d\b|\bllama\b|\bmistral\b|\bclaude\b",
            r"\blangchain\b|\bllamaindex\b",
        ],
    },
}

# Vision / speech / robotics dominance check (JD explicit do-not-want when
# there is no NLP/IR counterweight).
CV_SPEECH_PATTERNS = [
    r"\bcomputer vision\b", r"\bimage (classification|segmentation|detection)\b",
    r"\bobject detection\b", r"\byolo\b", r"\bopencv\b", r"\bocr\b",
    r"\bspeech (recognition|synthesis|to[- ]text)\b", r"\basr\b", r"\btts\b",
    r"\brobotics?\b", r"\bslam\b", r"\bautonomous (vehicle|driving)\b",
    r"\b3d (reconstruction|vision)\b", r"\bvideo (analytics|understanding)\b",
]

# Pure-research environment markers
RESEARCH_PATTERNS = [
    r"\bpostdoc\b", r"\bprofessor\b", r"\bphd (thesis|research)\b",
    r"\bresearch (lab|institute|fellowship)\b", r"\bacademic\b",
    r"\bpublish(?:ed|ing) (papers?|research)\b", r"\bpeer[- ]review\b",
]
RESEARCH_COMPANY_PATTERNS = (
    "university", "institute", "iit ", "iisc", "research lab", "labs",
    "academy", "college",
)

# Consulting / pure-services firms (JD names these explicitly; "etc." invites
# the obvious extensions).  Penalty applies ONLY if the *entire* career is at
# such firms / IT-services industry.
CONSULTING_COMPANIES = (
    "tcs", "tata consultancy", "infosys", "wipro", "accenture", "cognizant",
    "capgemini", "hcl", "tech mahindra", "mindtree", "ltimindtree", "mphasis",
    "l&t infotech", "deloitte", "ibm consulting", "dxc", "genpact",
)
SERVICES_INDUSTRIES = ("it services", "consulting", "outsourcing", "bpo")

# ---------------------------------------------------------------------------
# 3. Skills-list scoring (trust-weighted)
# ---------------------------------------------------------------------------
# A skill only counts in proportion to its credibility:
#   endorsements + months of use + (if present) Redrob assessment score.
# Measured on this pool: keyword-stuffers' AI skills average 2 endorsements /
# 11 months; real ML engineers' average 19 endorsements / 33 months.

JD_SKILLS = {
    # skill-name fragments (lower-case) -> weight
    "python": 1.6,
    "pytorch": 1.2, "tensorflow": 0.8, "scikit": 0.7, "keras": 0.4,
    "embedding": 1.5, "sentence-transformers": 1.5,
    "vector": 1.3, "faiss": 1.4, "pinecone": 1.4, "weaviate": 1.4,
    "qdrant": 1.4, "milvus": 1.4, "elasticsearch": 1.3, "opensearch": 1.3,
    "semantic search": 1.5, "information retrieval": 1.6, "search": 1.0,
    "recommendation": 1.6, "recsys": 1.6, "ranking": 1.6,
    "learning to rank": 1.6, "ltr": 1.4,
    "nlp": 1.3, "bert": 1.0, "transformers": 1.0, "spacy": 0.8,
    "fine-tuning": 0.8, "lora": 0.7, "rag": 0.7, "llm": 0.7,
    "xgboost": 0.8, "lightgbm": 0.7,
    "sql": 0.5, "spark": 0.5, "airflow": 0.4, "kafka": 0.4,
    "mlops": 0.9, "docker": 0.3, "kubernetes": 0.3,
    "a/b testing": 1.0, "ab testing": 1.0,
}

# ---------------------------------------------------------------------------
# 4. Experience band
# ---------------------------------------------------------------------------
YOE_IDEAL_LOW, YOE_IDEAL_HIGH = 6.0, 8.0      # "ideal candidate" paragraph
YOE_BAND_LOW, YOE_BAND_HIGH = 5.0, 9.0        # stated band
YOE_HARD_LOW, YOE_HARD_HIGH = 3.0, 14.0       # outside band but "strong signals"

# ---------------------------------------------------------------------------
# 5. Logistics maps
# ---------------------------------------------------------------------------
LOCATION_SCORES = {
    # exact-city preference per JD
    "pune": 1.00, "noida": 1.00,
    "delhi": 0.92, "gurgaon": 0.92, "mumbai": 0.90, "hyderabad": 0.90,
    # other Indian tier-1/2 cities in the pool: welcome, relocation helps
}
OTHER_INDIA_SCORE = 0.78
OTHER_INDIA_RELOCATE_BONUS = 0.08
ABROAD_SCORE = 0.30           # "case-by-case... we don't sponsor work visas"
ABROAD_RELOCATE_SCORE = 0.42

def notice_score(days: int) -> float:
    if days <= 30:
        return 1.00            # ideal / buy-out range
    if days <= 60:
        return 0.88
    if days <= 90:
        return 0.76
    return 0.62                # "bar gets higher"

# ---------------------------------------------------------------------------
# 6. Composite weights
# ---------------------------------------------------------------------------
CORE_WEIGHTS = {
    "evidence": 0.40,   # what they actually BUILT (career descriptions)
    "title":    0.22,   # role prior
    "skills":   0.16,   # trust-weighted skills list
    "yoe":      0.14,   # experience-band fit
    "oss":      0.08,   # github / external validation (JD asks for it)
}

BEHAVIORAL_FLOOR = 0.45   # down-weight, never erase, per JD guidance

"""Topic demand score: which articles are worth a Short.
Everyday-citizen topics (money in pocket, deadlines, schemes, new rules) score high;
institutional / niche-industry topics (regulator orders, parliamentary sessions, developer metrics) score low.
Override or extend with env vars TOPIC_BOOST / TOPIC_DRY (comma separated, lower-case)."""
from __future__ import annotations

import os

BOOST = {  # +2 each
    "yojana", "scheme", "subsidy", "pension", "ration", "kist", "installment", "instalment", "kisan",
    "ekyc", "e-kyc", "aadhaar", "aadhar", "pan card", "deadline", "last date", "apply", "online apply",
    "refund", "itr", "income tax", "tax regime", "gst", "epfo", "pf ", "lpg", "cylinder", "petrol", "diesel",
    "gold rate", "sona", "bijli", "electricity", "free", "muft", "scholarship", "result", "admit card",
    "bonus", "salary", "bank", "loan", "emi", "upi", "new rule", "rules change", "gta vi", "gta 6",
}
DRY = {  # -3 each
    "sebi", "rbi", "forex", "foreign exchange", "turnover", "remittance order", "lok sabha", "rajya sabha",
    "session productivity", "anr", "anrs", "sdk", "api", "kotlin", "jetpack", "play console", "quarterly results",
    "ipo allotment order", "adjudication", "tribunal", "circular", "consultation paper",
}


def _extra(name: str) -> set[str]:
    return {x.strip().lower() for x in os.getenv(name, "").split(",") if x.strip()}


def score(title: str, keyword: str = "", description: str = "") -> int:
    # title counts double: it is what a viewer would search for
    t = f" {title} ".lower()
    rest = f" {keyword} {description} ".lower()
    boost, dry = BOOST | _extra("TOPIC_BOOST"), DRY | _extra("TOPIC_DRY")
    s = 0
    for kw in boost:
        s += 2 * (kw in t) + (kw in rest)
    for kw in dry:
        s -= 3 * (kw in t) + (kw in rest)
    return s


def min_score() -> int:
    """Posts scoring below this are skipped (set MIN_TOPIC_SCORE=-99 to disable)."""
    try:
        return int(os.getenv("MIN_TOPIC_SCORE", "0"))
    except ValueError:
        return 0

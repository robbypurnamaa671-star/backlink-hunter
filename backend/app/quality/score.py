"""Backlink Hunter Quality Score (0-100) and a separate spam-risk indicator.

This is Backlink Hunter's own, rule-based score built only from what the
scanner saw on the public website. It is NOT Moz DA/PA, Ahrefs DR, or any
Google metric, and must never be presented as one.

Each factor yields a value from 0 to 1 or ``None`` (unavailable). The final
score is the weighted average of the available factors; unavailable factors
are listed so the UI can show them as unavailable instead of as zero.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

MODEL_VERSION = "1"

WEIGHTS = {
    "topical_relevance": 20,
    "content_quality": 20,
    "functionality": 12,
    "indexability": 12,
    "editorial_standards": 14,
    "outbound_links": 8,
    "suspicious_patterns": 9,
    "audience_engagement": 5,
}

LABELS = {
    "topical_relevance": "Topical relevance",
    "content_quality": "Content quality",
    "functionality": "Website functionality",
    "indexability": "Indexability signals",
    "editorial_standards": "Editorial standards",
    "outbound_links": "Outbound link patterns",
    "suspicious_patterns": "Suspicious content patterns",
    "audience_engagement": "Audience engagement",
}


@dataclass
class Factor:
    key: str
    value: Optional[float]
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "label": LABELS[self.key],
            "weight": WEIGHTS[self.key],
            "value": None if self.value is None else round(self.value, 3),
            "points": None if self.value is None else round(self.value * 100),
            "available": self.value is not None,
            "notes": self.notes,
        }


@dataclass
class QualityResult:
    score: int
    spam_score: int
    spam_risk: str
    factors: dict[str, dict[str, Any]]
    spam_flags: list[str]
    unavailable: list[str]
    model_version: str = MODEL_VERSION


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def topical_relevance(sig: dict, category: Optional[str], project_niche: Optional[str]) -> Factor:
    keywords = sig.get("keywords_checked") or []
    hits = sig.get("keyword_hits") or {}
    if not keywords:
        if project_niche and category:
            match = project_niche.lower() in category.lower() or category.lower() in project_niche.lower()
            return Factor("topical_relevance", 0.8 if match else 0.3,
                          [f"No project keywords set; category '{category}' {'matches' if match else 'differs from'} niche"])
        return Factor("topical_relevance", None, ["Add keywords to the project to measure relevance"])
    present = [k for k in keywords if hits.get(k, 0) > 0]
    coverage = len(present) / len(keywords)
    depth = _clamp(sum(min(hits.get(k, 0), 10) for k in keywords) / (len(keywords) * 5))
    value = 0.6 * coverage + 0.4 * depth
    notes = [f"{len(present)} of {len(keywords)} keywords found"]
    if present:
        notes.append("Found: " + ", ".join(present[:8]))
    return Factor("topical_relevance", _clamp(value), notes)


def content_quality(sig: dict, fields: dict) -> Factor:
    notes: list[str] = []
    if sig.get("home_word_count") is None:
        return Factor("content_quality", None, ["Homepage content unavailable"])
    v = 0.0
    avg = sig.get("content_avg_words")
    if avg is not None:
        v += 0.45 * _clamp((avg - 200) / 1000)
        notes.append(f"Sampled articles average {avg} words")
        paras = sig.get("content_avg_paragraphs") or 0
        v += 0.15 * _clamp(paras / 10)
    else:
        v += 0.25 * _clamp(sig["home_word_count"] / 800)
        notes.append("No article pages sampled; judged on homepage only")
    v += 0.1 * bool(sig.get("has_title")) + 0.1 * bool(sig.get("has_meta_description"))
    v += 0.1 * _clamp((sig.get("home_headings") or 0) / 6)
    v += 0.1 * bool(sig.get("has_article"))
    if not sig.get("has_meta_description"):
        notes.append("No meta description")
    if sig.get("js_heavy"):
        notes.append("Page is JavaScript-rendered; text may be incomplete")
    return Factor("content_quality", _clamp(v), notes)


def functionality(sig: dict, fields: dict) -> Factor:
    status = fields.get("http_status")
    if status is None:
        return Factor("functionality", None, ["Website did not respond"])
    notes: list[str] = []
    v = 0.4 if 200 <= status < 300 else 0.0
    if fields.get("https_available"):
        v += 0.25
    else:
        notes.append("No HTTPS")
    ms = fields.get("response_ms")
    if ms is not None:
        v += 0.15 * _clamp(1 - (ms - 800) / 4000)
        if ms > 3000:
            notes.append(f"Slow response ({ms} ms)")
    err = sig.get("error_ratio")
    if err is not None:
        v += 0.2 * (1 - err)
        if err > 0:
            notes.append(f"{int(err * 100)}% of fetched pages returned errors")
    return Factor("functionality", _clamp(v), notes)


def indexability(sig: dict, fields: dict) -> Factor:
    if fields.get("http_status") is None:
        return Factor("indexability", None, [])
    notes: list[str] = []
    v = 0.0
    if fields.get("meta_noindex"):
        notes.append("Homepage is noindex")
    else:
        v += 0.4
    if fields.get("robots_allows_crawl") is not False:
        v += 0.2
    else:
        notes.append("robots.txt blocks crawling")
    if fields.get("sitemap_found"):
        v += 0.2
    else:
        notes.append("No XML sitemap found")
    if sig.get("has_canonical"):
        v += 0.1
    if fields.get("robots_txt_found"):
        v += 0.1
    return Factor("indexability", _clamp(v), notes)


def editorial_standards(sig: dict) -> Factor:
    kp = sig.get("key_pages")
    if kp is None:
        return Factor("editorial_standards", None, [])
    v = 0.2 * kp.get("about", False) + 0.2 * kp.get("contact", False) + 0.15 * kp.get("privacy", False)
    v += 0.1 * kp.get("terms", False) + 0.15 * kp.get("editorial_policy", False) + 0.2 * bool(sig.get("has_author"))
    missing = [k.replace("_", " ") for k in ("about", "contact", "privacy", "editorial_policy") if not kp.get(k)]
    notes = ["Missing: " + ", ".join(missing)] if missing else ["About, contact, privacy and editorial pages found"]
    if not sig.get("has_author"):
        notes.append("No author information detected")
    return Factor("editorial_standards", _clamp(v), notes)


def outbound_links(sig: dict) -> Factor:
    ext = sig.get("home_external_links")
    if ext is None:
        return Factor("outbound_links", None, [])
    internal = sig.get("home_internal_links") or 0
    hosts = sig.get("home_external_hosts") or 0
    notes = [f"{ext} outbound links to {hosts} sites on the homepage"]
    v = 1.0
    if ext > 100:
        v -= 0.5
        notes.append("Very high number of outbound links")
    elif ext > 50:
        v -= 0.25
    if internal and ext > internal * 1.5:
        v -= 0.3
        notes.append("More outbound than internal links")
    if sig.get("sponsored_labels", 0) >= 5:
        v -= 0.2
        notes.append("Many 'sponsored' labels")
    return Factor("outbound_links", _clamp(v), notes)


def suspicious_patterns(sig: dict) -> Factor:
    spam = sig.get("spam_terms")
    if spam is None:
        return Factor("suspicious_patterns", None, [])
    sale = sig.get("link_sale_terms") or []
    v = 1.0 - 0.35 * len(spam) - 0.3 * len(sale)
    notes: list[str] = []
    if spam:
        notes.append("Spam-niche terms: " + ", ".join(spam[:6]))
    if sale:
        notes.append("Link-selling language: " + ", ".join(sale[:6]))
    if sig.get("paid_opportunity"):
        v -= 0.2
        notes.append("Opportunity page mentions paid placement")
    return Factor("suspicious_patterns", _clamp(v), notes or ["None detected"])


def audience_engagement(sig: dict) -> Factor:
    signals = {
        "comments": sig.get("has_comments"),
        "newsletter": sig.get("has_newsletter"),
        "RSS feed": sig.get("has_rss"),
        "social profiles": (sig.get("social_count") or 0) > 0,
    }
    if sig.get("home_word_count") is None:
        return Factor("audience_engagement", None, ["Not measurable"])
    present = [k for k, v in signals.items() if v]
    if not present:
        # Absence of public signals is not proof of no audience: mark unavailable.
        return Factor("audience_engagement", None, ["No public engagement signals found (traffic data is not available)"])
    return Factor("audience_engagement", _clamp(len(present) / 3), ["Public signals: " + ", ".join(present)])


def spam_risk(sig: dict, fields: dict, factors: dict[str, Factor]) -> tuple[int, str, list[str]]:
    flags: list[str] = []
    s = 0
    spam = sig.get("spam_terms") or []
    sale = sig.get("link_sale_terms") or []
    if spam:
        s += min(45, 18 * len(spam))
        flags.append(f"Spam-niche terms ({', '.join(spam[:4])})")
    if sale:
        s += min(40, 20 * len(sale))
        flags.append(f"Link-selling language ({', '.join(sale[:4])})")
    if sig.get("paid_opportunity"):
        s += 10
        flags.append("Paid placement offered")
    ext = sig.get("home_external_links") or 0
    if ext > 100:
        s += 15
        flags.append("Excessive outbound links on homepage")
    if (sig.get("sponsored_labels") or 0) >= 5:
        s += 10
        flags.append("Many sponsored posts")
    avg = sig.get("content_avg_words")
    if avg is not None and avg < 250:
        s += 10
        flags.append("Thin article content")
    kp = sig.get("key_pages") or {}
    if kp and not kp.get("about") and not kp.get("contact"):
        s += 10
        flags.append("No about or contact page")
    if fields.get("meta_noindex"):
        s += 10
        flags.append("Homepage set to noindex")
    cats = sig.get("category_scores") or {}
    if len([c for c, n in cats.items() if n >= 3]) >= 7:
        s += 10
        flags.append("Covers many unrelated topics (possible link farm)")
    s = min(100, s)
    level = "high" if s >= 50 else "medium" if s >= 25 else "low"
    return s, level, flags


def compute_quality(fields: dict, project_keywords: Optional[list[str]] = None, project_niche: Optional[str] = None) -> QualityResult:
    sig = dict(fields.get("signals") or {})
    if project_keywords is not None:
        sig.setdefault("keywords_checked", project_keywords)
    factors = {
        "topical_relevance": topical_relevance(sig, fields.get("category"), project_niche),
        "content_quality": content_quality(sig, fields),
        "functionality": functionality(sig, fields),
        "indexability": indexability(sig, fields),
        "editorial_standards": editorial_standards(sig),
        "outbound_links": outbound_links(sig),
        "suspicious_patterns": suspicious_patterns(sig),
        "audience_engagement": audience_engagement(sig),
    }
    available = {k: f for k, f in factors.items() if f.value is not None}
    total_w = sum(WEIGHTS[k] for k in available)
    score = round(sum(WEIGHTS[k] * f.value for k, f in available.items()) / total_w * 100) if total_w else 0
    spam_score, level, flags = spam_risk(sig, fields, factors)
    if level == "high":
        score = min(score, 40)  # a high-risk site can't rank as a good opportunity
    return QualityResult(
        score=int(score),
        spam_score=spam_score,
        spam_risk=level,
        factors={k: f.as_dict() for k, f in factors.items()},
        spam_flags=flags,
        unavailable=[LABELS[k] for k, f in factors.items() if f.value is None],
    )

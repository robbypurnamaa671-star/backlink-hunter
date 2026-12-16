"""Find and verify publishing opportunities.

Step 1 (candidates): URLs whose path or link text look like a submission,
resource or partner page.
Step 2 (verification): the candidate page itself is fetched and its content
is checked. A keyword in the URL is never enough: the page must contain
instructions, guidelines or an invitation, and must not say submissions are
closed.
Step 3 (classification): guest_post, editorial, resource_page, directory,
community, partnership or unknown, with a confidence and evidence snippets.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urlsplit

from app.scanner.html import Link, PageInfo

OPPORTUNITY_TYPES = (
    "guest_post",
    "editorial",
    "resource_page",
    "directory",
    "community",
    "partnership",
    "unknown",
)

# ---------------------------------------------------------------- candidates
URL_PATTERNS: list[tuple[re.Pattern, int]] = [
    (re.compile(r"write[-_]?for[-_]?(us|me)"), 10),
    (re.compile(r"guest[-_]?(post|blog|author|contributor|article|writer)s?"), 10),
    (re.compile(r"(submission|submit)[-_]?(guidelines|an?[-_]?article|a[-_]?post|your[-_]?(story|article|post|site|link|business))"), 9),
    (re.compile(r"contribut(e|or|ors|ing|ion)"), 8),
    (re.compile(r"(editorial|writer|writing|pitch)[-_]?(guidelines|policy|submissions?)"), 8),
    (re.compile(r"become[-_]?a[-_]?(contributor|writer|author)"), 9),
    (re.compile(r"(add|submit|list)[-_]?(your[-_]?)?(site|listing|business|url|link|company)"), 7),
    (re.compile(r"(^|/)(resources?|useful[-_]?links|links|recommended[-_]?(tools|resources|sites))(/|$)"), 5),
    (re.compile(r"(^|/)(partners?|partnerships?|collaborat(e|ion))(/|$)"), 5),
    (re.compile(r"(^|/)(submit|submissions?|pitch)(/|$)"), 7),
    (re.compile(r"(kirim[-_]?(artikel|tulisan)|menulis[-_]?untuk[-_]?kami|kontributor)"), 9),  # Indonesian
]
TEXT_PATTERNS: list[tuple[re.Pattern, int]] = [
    (re.compile(r"\bwrite for (us|me)\b", re.I), 10),
    (re.compile(r"\bguest (post|posting|blogging|author|contributor)s?\b", re.I), 10),
    (re.compile(r"\b(submit|send) (an? |your )?(article|post|story|guest post|pitch)\b", re.I), 9),
    (re.compile(r"\bbecome an? (contributor|writer|author)\b", re.I), 9),
    (re.compile(r"\bcontribut(e|or|ors)\b", re.I), 7),
    (re.compile(r"\b(submission|editorial|writer'?s?|pitch) guidelines\b", re.I), 9),
    (re.compile(r"\b(add|submit|list) (your )?(site|business|listing|url|company)\b", re.I), 7),
    (re.compile(r"^\s*(resources|useful links|recommended (tools|resources))\s*$", re.I), 5),
    (re.compile(r"^\s*(partners?|partner with us|partnerships?)\s*$", re.I), 5),
    (re.compile(r"\b(kirim artikel|kirim tulisan|menulis untuk kami|jadi kontributor)\b", re.I), 9),
]
# Probed only when no opportunity link was found on the site (max 2 requests).
COMMON_PATHS = ["/write-for-us", "/contribute"]

# Do not probe these: they are about paying for placement, not editorial links.
EXCLUDE_URL = re.compile(r"(advertis|sponsor|media[-_]?kit|rate[-_]?card|login|signin|sign[-_]?in|wp-admin|cart|checkout|account)", re.I)


def score_candidate(link: Link) -> int:
    path = urlsplit(link.url).path.lower()
    if EXCLUDE_URL.search(path):
        return 0
    best = 0
    for pat, w in URL_PATTERNS:
        if pat.search(path):
            best = max(best, w)
    for pat, w in TEXT_PATTERNS:
        if link.text and pat.search(link.text):
            best = max(best, w)
    return best


def find_candidates(links: list[Link], sitemap_urls: list[str], limit: int = 6) -> list[tuple[str, int]]:
    scored: dict[str, int] = {}
    for link in links:
        s = score_candidate(link)
        if s:
            scored[link.url] = max(scored.get(link.url, 0), s)
    for url in sitemap_urls:
        s = score_candidate(Link(url=url, text="", rel=[]))
        if s >= 7:  # only strong URL patterns from sitemaps (they have no link text)
            scored[url] = max(scored.get(url, 0), s)
    ranked = sorted(scored.items(), key=lambda kv: (-kv[1], len(kv[0])))
    return ranked[:limit]


# -------------------------------------------------------------- verification
TYPE_SIGNALS: dict[str, list[tuple[str, float]]] = {
    "guest_post": [
        (r"\bguest (post|posts|posting|blogging|author|authors|contributor)s?\b", 2.0),
        (r"\bwrite for (us|me)\b", 2.0),
        (r"\bwe (accept|welcome|are accepting|publish) guest\b", 3.0),
        (r"\bmenulis untuk kami\b|\bartikel tamu\b", 2.0),
    ],
    "editorial": [
        (r"\b(editorial|submission|writer'?s?|contributor) guidelines\b", 2.5),
        (r"\bpitch(es)? (us|to)\b|\bsend (us )?(your )?pitch\b", 2.0),
        (r"\bbecome an? (contributor|writer|columnist)\b", 2.5),
        (r"\b(our )?editors? (will )?review\b", 1.5),
        (r"\bkirim (artikel|tulisan)\b|\bkontributor\b", 2.0),
    ],
    "resource_page": [
        (r"\b(useful|helpful|recommended) (resources|links|tools|sites)\b", 2.0),
        (r"\bresources? (page|list)\b", 1.5),
        (r"\bsuggest an? (resource|link|tool)\b", 2.5),
    ],
    "directory": [
        (r"\b(business|web|link|local) directory\b", 2.5),
        (r"\b(add|submit|list) (your )?(site|business|listing|url|company)\b", 2.5),
        (r"\bfree listing\b", 2.0),
    ],
    "community": [
        (r"\b(forum|community|members?) (guidelines|rules)\b", 2.0),
        (r"\b(submit|share) (a |your )?(link|story|news|project)\b", 2.0),
        (r"\bjoin (our|the) community\b", 1.5),
    ],
    "partnership": [
        (r"\bpartner(ship)? (with us|program|opportunit(y|ies))\b", 2.5),
        (r"\bbecome a partner\b", 2.5),
        (r"\b(collaborat(e|ion)) (with us|opportunit(y|ies))\b", 2.0),
        (r"\bco[- ]?marketing\b", 1.5),
    ],
}

INSTRUCTION_SIGNALS: list[tuple[str, float, str]] = [
    (r"\b\d{3,4}\s*(\+|-|to|–)?\s*(\d{3,4}\s*)?words?\b", 1.5, "word count requirement"),
    (r"\b(original|unique|unpublished|plagiarism[- ]free)\b.{0,60}\b(content|article|post|work)s?\b", 1.5, "originality requirement"),
    (r"\b(send|email|emailing|submit|pitch|contact)\b.{0,80}\b(to|at|via)\b.{0,40}(@|\bform\b|\bemail\b)", 1.5, "how to submit"),
    (r"\b(topics?|subjects?) (we|that we) (cover|accept|are interested in|publish)\b", 1.0, "accepted topics"),
    (r"\b(do-?follow|no-?follow|author bio|bio link|one link|two links|links? (in|within) the (content|body|bio))\b", 1.0, "link policy"),
    (r"\b(images?|screenshots?|headings?|formatting|google docs?|word document)\b", 0.5, "formatting rules"),
    (r"\b(we('|’)ll|we will) (get back|respond|reply|review)\b", 1.0, "response process"),
    (r"\b(guidelines|requirements|what we('|’)re looking for|what we look for|how to submit)\b", 1.0, "guidelines section"),
]

NEGATIVE_SIGNALS = [
    r"\b(no longer|not currently|currently not|aren'?t|are not|do not|don'?t) (accept|accepting|taking|publish|publishing)\b.{0,40}\b(guest|submissions?|contribut|articles?|posts?|pitches)",
    r"\bsubmissions? (are |is )?(currently )?(closed|paused|suspended)\b",
    r"\b(we have|we've) (stopped|paused) (accepting|taking)\b",
    r"\bnot accepting (new )?(guest|submissions?|contribut|writers?)",
    r"\bno guest posts?\b",
]
SOFT_404 = re.compile(r"\b(page not found|404 error|nothing (was )?found|this page (doesn'?t|does not) exist)\b", re.I)
PAID_SIGNALS = [
    r"\b(sponsored|paid) (post|article|content|guest post)s?\b.{0,80}(\$|usd|€|£|price|fee|cost|rate)",
    r"(\$|usd|€|£)\s?\d+.{0,40}\b(per|a|each) (post|article|link)\b",
    r"\b(price|pricing|rates?) (for|of) (guest|sponsored) posts?\b",
    r"\bbuy (a )?(guest post|backlinks?|links?)\b",
]
INVITE_SIGNALS = [
    r"\b(we|i) (accept|welcome|are (always )?looking for|are accepting|invite|love to hear)\b",
    r"\b(interested in|want to) (writing|contributing|write|contribute)\b",
    r"\bsend (us )?(your )?(pitch|idea|draft|article|submission)\b",
    r"\b(submit|apply)\b.{0,30}\b(here|below|form|today|now)\b",
    r"\bsuggest an? (resource|link|site|tool)\b",
    r"\bknow (of )?an? .{0,40}\b(we|that we) (missed|should add)\b",
    r"\bkami menerima\b|\bsilakan kirim\b",
]


@dataclass
class Verification:
    url: str
    title: Optional[str]
    opportunity_type: str
    accepts_submissions: str  # yes|no|unclear
    confidence: float
    verified: bool
    paid_only: bool
    evidence: list[str] = field(default_factory=list)
    requirements: list[str] = field(default_factory=list)
    contact_email: Optional[str] = None
    type_scores: dict[str, float] = field(default_factory=dict)


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\s{2,}|\s•\s", text)
    return [p.strip() for p in parts if 15 <= len(p.strip()) <= 400]


def _snippets(sentences: list[str], patterns: list[str], limit: int) -> list[str]:
    out: list[str] = []
    for s in sentences:
        if any(re.search(p, s, re.I) for p in patterns):
            snip = s[:240]
            if snip not in out:
                out.append(snip)
        if len(out) >= limit:
            break
    return out


def verify_page(page: PageInfo, status: Optional[int], candidate_score: int = 0) -> Verification:
    text = page.text
    low = text.lower()
    title = page.title
    head = " ".join([title or ""] + page.headings[:10]).lower()

    if status is None or status >= 400 or (page.word_count < 300 and SOFT_404.search(head + " " + low[:500])):
        return Verification(page.url, title, "unknown", "no", 0.0, False, False,
                            evidence=[f"Page not available (HTTP {status})" if status and status >= 400 else "Page appears to be a 'not found' page"])

    type_scores: dict[str, float] = {}
    for t, sigs in TYPE_SIGNALS.items():
        s = 0.0
        for pat, w in sigs:
            hits = len(re.findall(pat, low))
            if hits:
                s += w * min(hits, 3)
                if re.search(pat, head):
                    s += w  # signal in title/headings counts extra
        if s:
            type_scores[t] = round(s, 2)

    # Resource pages: verify by structure (many outbound links in content), not just the word.
    if "resource_page" in type_scores or re.search(r"\b(resources|useful links|recommended)\b", head):
        ext = len(page.external_links)
        if ext >= 10:
            type_scores["resource_page"] = type_scores.get("resource_page", 0) + min(ext / 10, 4)

    instr_hits = [(label, w) for pat, w, label in INSTRUCTION_SIGNALS if re.search(pat, low, re.I)]
    instruction_score = sum(w for _, w in instr_hits)
    invites = sum(1 for p in INVITE_SIGNALS if re.search(p, low, re.I))
    negative = any(re.search(p, low, re.I) for p in NEGATIVE_SIGNALS)
    paid = any(re.search(p, low, re.I) for p in PAID_SIGNALS)

    if type_scores:
        best_type = max(type_scores, key=type_scores.get)
        best = type_scores[best_type]
    else:
        best_type, best = "unknown", 0.0
    # Guest-post and editorial wording often co-occur; prefer guest_post when it's explicit.
    if best_type == "editorial" and type_scores.get("guest_post", 0) >= best * 0.8:
        best_type = "guest_post"

    sentences = _sentences(text)
    evidence_patterns = [p for p, _ in TYPE_SIGNALS.get(best_type, [])] + INVITE_SIGNALS
    evidence = _snippets(sentences, evidence_patterns, 4)
    req_patterns = [p for p, _, _ in INSTRUCTION_SIGNALS[:5]]
    requirements = _snippets(sentences, req_patterns, 6)
    if negative:
        evidence = _snippets(sentences, NEGATIVE_SIGNALS, 2) + evidence

    # Confidence blends: type wording, concrete instructions, explicit invitation, URL match.
    conf = min(best / 8, 1.0) * 0.40 + min(instruction_score / 5, 1.0) * 0.30 + min(invites / 2, 1.0) * 0.20
    conf += min(candidate_score / 10, 1.0) * 0.10
    link_list = best_type == "resource_page" and len(page.external_links) >= 10
    if page.word_count < 120 and not link_list:
        conf *= 0.6  # thin page: probably just a link or a stub
    if negative:
        conf *= 0.3
    conf = round(min(conf, 1.0), 2)

    if negative:
        accepts = "no"
    elif best_type in ("guest_post", "editorial") and instruction_score >= 2.5 and invites >= 1 and conf >= 0.55:
        accepts = "yes"
    elif best_type in ("directory", "community", "partnership", "resource_page") and conf >= 0.5 and (invites or instruction_score >= 2):
        accepts = "yes"
    else:
        accepts = "unclear"
    if best < 2.0:
        best_type = "unknown"

    emails = [e for e in page.emails if "@" in e]
    preferred = [e for e in emails if re.match(r"(editor|editorial|submissions?|contribut|guest|write|pitch|content|hello|contact)", e)]
    contact = (preferred or emails or [None])[0]

    return Verification(
        url=page.url,
        title=title,
        opportunity_type=best_type,
        accepts_submissions=accepts,
        confidence=conf,
        verified=accepts == "yes",
        paid_only=paid,
        evidence=evidence,
        requirements=requirements,
        contact_email=contact,
        type_scores=type_scores,
    )

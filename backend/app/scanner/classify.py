"""Language, country and category detection. Everything returns None (unavailable)
instead of guessing when the evidence is weak."""
from __future__ import annotations

import re
from collections import Counter
from typing import Optional

from app.scanner.domains import public_suffix
from app.scanner.html import PageInfo

# Small stop-word lists for a fallback guess when <html lang> is missing.
STOPWORDS = {
    "en": "the and of to in is that for it with as was on are this be by you your from or have not",
    "id": "yang dan di dengan untuk dari ini itu dalam tidak akan pada adalah ke juga atau karena kami anda",
    "ms": "yang dan di dengan untuk dari ini itu dalam tidak akan pada ialah ke juga atau kerana kami anda",
    "es": "el la de que y en los del se las por un para con una su al es lo como más",
    "pt": "o a de que e do da em um para com não uma os no se na por mais as dos",
    "fr": "le la les de des et un une du en est que pour dans qui pas sur au avec",
    "de": "der die und in den von zu das mit sich des auf für ist im dem nicht ein eine",
    "it": "il di che e la per un in è una sono del della con non le si da al",
    "nl": "de het een en van in is dat op te zijn voor met niet aan er die",
}
_SW = {lang: set(words.split()) for lang, words in STOPWORDS.items()}

# Country-code TLDs commonly used as generic TLDs; they say nothing about location.
GENERIC_CCTLDS = {
    "io", "co", "me", "tv", "ai", "app", "ly", "fm", "gg", "to", "cc", "ws", "nu", "la", "is", "it",
    "so", "sh", "ac", "vc", "pw", "xyz", "im", "am", "ag", "bz", "tk", "ml", "ga", "cf", "gq", "dev",
}

COUNTRY_NAMES = {
    "united states": "US", "usa": "US", "united kingdom": "GB", "uk": "GB", "great britain": "GB",
    "indonesia": "ID", "malaysia": "MY", "singapore": "SG", "australia": "AU", "canada": "CA",
    "india": "IN", "germany": "DE", "deutschland": "DE", "france": "FR", "spain": "ES", "españa": "ES",
    "italy": "IT", "italia": "IT", "netherlands": "NL", "brazil": "BR", "brasil": "BR", "philippines": "PH",
    "new zealand": "NZ", "ireland": "IE", "south africa": "ZA", "nigeria": "NG", "pakistan": "PK",
    "thailand": "TH", "vietnam": "VN", "japan": "JP", "mexico": "MX", "méxico": "MX",
}

CATEGORIES: dict[str, list[str]] = {
    "Technology": ["software", "technology", "tech", "app", "developer", "programming", "ai", "cloud", "gadget", "saas", "cybersecurity", "coding"],
    "Marketing & SEO": ["marketing", "seo", "content marketing", "social media", "advertising", "branding", "digital marketing", "ppc", "email marketing"],
    "Business": ["business", "startup", "entrepreneur", "management", "leadership", "small business", "productivity", "sales", "ecommerce"],
    "Finance": ["finance", "money", "investing", "loan", "credit", "insurance", "banking", "crypto", "stock", "budget", "tax", "keuangan"],
    "Health & Fitness": ["health", "fitness", "wellness", "medical", "nutrition", "diet", "workout", "mental health", "yoga", "kesehatan"],
    "Travel": ["travel", "tourism", "hotel", "destination", "trip", "vacation", "flight", "backpacking", "wisata"],
    "Food & Drink": ["recipe", "food", "cooking", "restaurant", "kitchen", "baking", "drink", "coffee", "resep", "kuliner"],
    "Education": ["education", "learning", "school", "student", "course", "university", "teacher", "study", "pendidikan", "belajar"],
    "Lifestyle": ["lifestyle", "beauty", "fashion", "style", "home decor", "self improvement", "relationships"],
    "Home & Garden": ["home improvement", "garden", "gardening", "diy", "interior", "furniture", "renovation"],
    "Parenting & Family": ["parenting", "mom", "baby", "kids", "family", "pregnancy"],
    "Real Estate": ["real estate", "property", "mortgage", "realtor", "housing", "properti"],
    "Automotive": ["car", "cars", "automotive", "vehicle", "motorcycle", "auto", "otomotif"],
    "Sports": ["sports", "football", "soccer", "basketball", "running", "cycling", "golf", "olahraga"],
    "Entertainment": ["movie", "music", "entertainment", "celebrity", "tv show", "film", "anime"],
    "Gaming": ["gaming", "games", "video game", "esports", "playstation", "xbox", "nintendo"],
    "News & Media": ["news", "breaking", "politics", "magazine", "journal", "berita"],
    "Science & Environment": ["science", "research", "environment", "climate", "sustainability", "energy", "space"],
    "Legal": ["law", "legal", "lawyer", "attorney", "court", "hukum"],
    "Pets": ["pet", "pets", "dog", "cat", "veterinary"],
}


def detect_language(page: PageInfo, content_language: Optional[str] = None) -> tuple[Optional[str], Optional[str]]:
    if page.html_lang:
        code = page.html_lang.split("-")[0].split("_")[0].lower()
        if 2 <= len(code) <= 3:
            return code, "html_lang"
    if content_language:
        code = content_language.split(",")[0].split("-")[0].strip().lower()
        if 2 <= len(code) <= 3:
            return code, "http_header"
    words = re.findall(r"[a-zà-ÿ]+", page.text.lower())[:3000]
    if len(words) < 50:
        return None, None
    counts = Counter(words)
    scores = {lang: sum(counts[w] for w in sw) / len(words) for lang, sw in _SW.items()}
    best = max(scores, key=scores.get)
    ranked = sorted(scores.values(), reverse=True)
    if ranked[0] >= 0.08 and ranked[0] >= ranked[1] * 1.4:
        return best, "text_heuristic"
    return None, None


def _country_from_value(v: str) -> Optional[str]:
    v = v.strip()
    if len(v) == 2 and v.isalpha():
        return v.upper()
    return COUNTRY_NAMES.get(v.lower())


def detect_country(host: str, pages: list[PageInfo]) -> tuple[Optional[str], Optional[str]]:
    """Return (ISO country code, source) or (None, None) when not reliably identifiable."""
    suffix = public_suffix(host)
    last = suffix.split(".")[-1] if suffix else ""
    if len(last) == 2 and last not in GENERIC_CCTLDS:
        return ("GB" if last == "uk" else last.upper()), "cctld"
    schema: list[str] = []
    for p in pages:
        for c in p.schema_countries:
            code = _country_from_value(c)
            if code:
                schema.append(code)
    if schema:
        code, n = Counter(schema).most_common(1)[0]
        if n == len(schema):
            return code, "structured_data"
    home = pages[0] if pages else None
    if home:
        regions = {h.split("-")[1].upper() for h in home.hreflangs if "-" in h and h.lower() != "x-default"}
        # A single regional hreflang (e.g. only "en-AU") points to one target market.
        if len(regions) == 1 and len(home.hreflangs) <= 2:
            region = regions.pop()
            if len(region) == 2:
                return region, "hreflang"
        if home.html_lang and "-" in home.html_lang:
            region = home.html_lang.split("-")[1].upper()
            # en-US / en-GB on its own is a weak signal (templates default to it); skip those.
            if len(region) == 2 and home.html_lang.lower() not in ("en-us", "en-gb"):
                return region, "html_lang_region"
    return None, None


def detect_category(pages: list[PageInfo]) -> tuple[Optional[str], dict[str, int]]:
    blob_parts: list[str] = []
    for i, p in enumerate(pages[:5]):
        weight = 3 if i == 0 else 1
        blob_parts.extend([(p.title or "")] * weight)
        blob_parts.extend([(p.meta_description or "")] * weight)
        blob_parts.extend(p.headings[:30])
        blob_parts.append(p.text[:4000])
    blob = " " + re.sub(r"[^a-z0-9à-ÿ ]+", " ", " ".join(blob_parts).lower()) + " "
    scores: dict[str, int] = {}
    for cat, words in CATEGORIES.items():
        n = sum(blob.count(f" {w} ") for w in words)
        if n:
            scores[cat] = n
    if not scores:
        return None, {}
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    if ranked[0][1] < 3:
        return None, scores
    return ranked[0][0], scores

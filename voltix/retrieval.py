"""Small-corpus bilingual lexical ranking. Vocabulary is owned by catalog data."""

import re, unicodedata, math

STOP = set(
    "at no or all not anymore a an the is are was can could would should i my me do does to of on for in it what how when where please with and or be this that you your about هل كيف متى اين وش ايش كم انا عندي لي من في على الى اريد ابغى ابي ممكن لو اذا هو هي هذا هذه ما مع عن و problem problems issue issues مشكله مشاكل".split()
)


def normalize(value):
    value = "".join(c for c in unicodedata.normalize("NFKD", value.lower()) if not unicodedata.combining(c))
    return re.sub(r"[^\w]+", " ", value.translate(str.maketrans("أإآىة", "ااايه"))).strip()


def terms(value):
    words = normalize(value).split()
    result = set()
    for w in words:
        if w in STOP:
            continue
        if re.match(r"[\u0600-\u06ff]", w):
            if w.startswith("ال") and len(w) > 4:
                w = w[2:]
            elif w.startswith("وال") and len(w) > 5:
                w = w[3:]
        elif len(w) > 4 and w.endswith("s"):
            w = w[:-1]
        result.add(w)
    return result


def rank(query, rows, fields, limit=5, relative_floor=0.45, exclusions=None):
    q = terms(query)
    if not q:
        return []
    docs = [[(weight, terms(value), normalize(value)) for weight, value in fields(row)] for row in rows]
    document_terms = [set().union(*(x[1] for x in doc)) for doc in docs]
    idf = {term: math.log(1 + (len(rows) + 1) / (1 + sum(term in ds for ds in document_terms))) for term in q}
    scored = []
    for row, doc, ds in zip(rows, docs, document_terms):
        # Drop only the ambiguous phrase for the affected document. Other
        # terms, including an explicit second intent, remain searchable.
        allowed = q
        if exclusions and row["id"] in exclusions:
            scoped = " " + normalize(query) + " "
            for phrase in exclusions[row["id"]]:
                scoped = scoped.replace(" " + normalize(phrase) + " ", " ")
            allowed = terms(scoped)
        matched = allowed & ds
        if not matched:
            continue
        score = sum(idf[t] * max(w for w, ts, _ in doc if t in ts) for t in matched) / math.sqrt(len(q))
        score += sum(w * 1.2 for w, _, v in doc if len(normalize(query)) >= 3 and normalize(query) in v)
        scored.append((score, row))
    if not scored:
        return []
    ranked = sorted(scored, key=lambda x: -x[0])
    return [row for score, row in ranked[:limit] if score >= ranked[0][0] * relative_floor]


def knowledge(query, catalog):
    return rank(
        query,
        catalog["articles"] + catalog["knowledge"],
        lambda a: [
            (4, " ".join(a["title"])),
            (3, " ".join(a["keywords"])),
            (1, " ".join(a["body"])),
            (2, " ".join(a["desc"])),
        ],
        exclusions=catalog.get("knowledge_exclusions"),
    )


def products(query, catalog):
    # Rank explicitly coordinated terms independently when each names a product.
    # A complete name in one part must not swallow a partial model in the other.
    parts = re.split(r"\s+(?:and|versus|vs\.?|و|مع|مقابل|&)\s+|[,،]", query, flags=re.I)
    if 1 < len(parts) <= 5:
        groups = [_product_matches(part, catalog) for part in parts]
        if all(groups):
            return list({p["id"]: p for group in groups for p in group[:2]}.values())[:5]
    return _product_matches(query, catalog)


def _product_matches(query, catalog):
    aliases = catalog["search_aliases"]
    cats = {c["id"]: c for c in catalog["categories"]}
    # If one or more complete model names/identifiers appear, return those exact
    # models only; generic words shared across families must not add unrelated results.
    normalized = " " + normalize(query) + " "
    exact = [
        p
        for p in catalog["products"]
        if any(" " + normalize(v) + " " in normalized for v in (p["name"], p["id"]))
    ]
    if exact:
        return sorted(
            exact,
            key=lambda p: min(
                (
                    normalized.find(" " + normalize(v) + " ")
                    for v in (p["name"], p["id"])
                    if " " + normalize(v) + " " in normalized
                ),
                default=0,
            ),
        )
    return rank(
        query,
        catalog["products"],
        lambda p: [
            (5, p["name"]),
            (4, p["brand"] + " " + aliases.get(p["brand"], "")),
            (
                2,
                " ".join(
                    [cats[p["category"]]["en"], cats[p["category"]]["ar"], aliases.get(p["category"], "")]
                ),
            ),
            (4, aliases.get(p["id"], "")),
            (
                1,
                " ".join(p["description"])
                + " "
                + " ".join(s["en"] + " " + s["ar"] + " " + s["value"] for s in p["specs"]),
            ),
        ],
    )

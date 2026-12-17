from app.schemas.evidence import Evidence


def dedupe_and_filter(items: list[Evidence], min_score: float) -> list[Evidence]:
    seen, out = set(), []
    for e in sorted(items, key=lambda x: x.relevance_score, reverse=True):
        key = (e.title, e.excerpt)
        if key in seen or e.relevance_score < min_score:
            continue
        seen.add(key)
        out.append(e)
    return out

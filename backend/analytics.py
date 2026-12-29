from collections import Counter
from datetime import date, timedelta

from backend.domain import same_language


def aggregate(items, minimum=2):
    counts = Counter()
    groups = {}
    for x in items:
        counts[x["overall_sentiment"]] += 1
        for a in x["attributes"]:
            g = groups.setdefault(
                a["attribute_id"],
                dict(
                    id=a["attribute_id"],
                    label=a["attribute"],
                    mentions=0,
                    counts=Counter(),
                    links=[],
                    suggestions=[],
                ),
            )
            g["mentions"] += 1
            g["counts"][a["sentiment"]] += 1
            g["links"].append(x["analysis_id"])
            if a["recommended_improvement_area"]:
                g["suggestions"].append(a["recommended_improvement_area"])
    for g in groups.values():
        g["recurring"] = [
            key for key in ["Negative", "Positive"] if g["counts"][key] >= minimum
        ]
    return dict(
        total=len(items),
        counts=counts,
        attributes=sorted(groups.values(), key=lambda g: (-g["mentions"], g["label"])),
    )


def filtered(
    items, start=None, end=None, attribute=None, language=None, sentiment=None
):
    def matches(x):
        d = (x["review_date"] or x["processed_at"])[:10]
        return (
            (not start or d >= str(start))
            and (not end or d <= str(end))
            and (not language or same_language(x["language"], language))
            and (
                any(
                    a["attribute_id"] == attribute
                    and (not sentiment or a["sentiment"] == sentiment)
                    for a in x["attributes"]
                )
                if attribute
                else not sentiment or x["overall_sentiment"] == sentiment
            )
        )

    return list(filter(matches, items))


def trends(
    items, start: date | None, end: date | None, attribute, language, sentiment, minimum
):
    current = filtered(items, start, end, None, language)
    selection = filtered(current, attribute=attribute, sentiment=sentiment)
    previous = None
    if start and end and end >= start and start.toordinal() > (end - start).days + 1:
        previous = aggregate(
            filtered(
                items,
                start - (end - start) - timedelta(days=1),
                start - timedelta(days=1),
                None,
                language,
            ),
            minimum,
        )
    return dict(
        schema_version="1.0",
        **aggregate(current, minimum),
        previous=previous,
        review_links=[x["analysis_id"] for x in selection],
        matched=len(selection),
    )

from backend.domain import Business, Review, taxonomy

CASES = [
    (
        "R101",
        "The staff were very friendly and helpful. The service was quick, but the waiting area was not clean. Prices are also slightly expensive.",
        3,
        "Mixed",
        {
            "staff_behaviour": "Positive",
            "service_quality": "Positive",
            "cleanliness": "Negative",
            "pricing": "Negative",
        },
    ),
    (
        "R102",
        "Great, another hour in line before we could get a table.",
        5,
        "Negative",
        {"waiting_time": "Negative"},
    ),
    ("R103", "சேவை நன்றாக இருந்தது.", 5, "Positive", {"service_quality": "Positive"}),
    (
        "R104",
        "The waiting area has six seats.",
        None,
        "Neutral",
        {"facilities": "Neutral"},
    ),
    (
        "R105",
        "The soup tasted wonderful but the dessert tasted awful.",
        3,
        "Mixed",
        {"taste": "Mixed"},
    ),
    (
        "R106",
        "स्टाफ अच्छा था लेकिन बिल गलत था।",
        3,
        "Mixed",
        {"staff_behaviour": "Positive", "billing": "Negative"},
    ),
    (
        "R107",
        "Such helpful staff! The tables were filthy and the prices were too high.",
        2,
        "Mixed",
        {
            "staff_behaviour": "Positive",
            "cleanliness": "Negative",
            "pricing": "Negative",
        },
    ),
]


def business(i=0, s="s1"):
    name = ["Cedar", "Orchid", "Harbor", "Aspen", "Juniper", "Pine"][i]
    return Business(
        brand_id=f"b{i + 1}",
        store_id=s,
        brand_name=name,
        business_name=name + (" East" if s == "s1" else " West"),
        business_category=[
            "Restaurant",
            "Hospital",
            "Retail",
            "Banking",
            "Automobile",
            "Retail",
        ][i],
        gbp_location_id="001" if s == "s1" else "002",
        services=[],
        config_version="1",
    )


def case(i):
    rid, text, stars, *_ = CASES[i]
    b = business(int(i in (3, 5)))
    return Review(
        business=b,
        review_id=rid,
        review_text=text,
        star_rating=stars,
        source="excel",
        review_date=f"2026-12-0{i + 1}",
    ), dict(nodes=taxonomy(b, []), languages=["en", "ta", "hi"])

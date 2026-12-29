import re
from datetime import UTC, date, datetime
from hashlib import sha256
from typing import Annotated, Literal

import rfc8785
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator


def valid(v: str):
    if not v.strip() or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]|[\ud800-\udfff]", v):
        raise ValueError("invalid text")
    return v


def identifier(v):
    if v != v.strip():
        raise ValueError("ID whitespace")
    return valid(v)


ID = Annotated[str, Field(max_length=128), AfterValidator(identifier)]
Text = Annotated[str, Field(max_length=1500), AfterValidator(valid)]
Lang = Annotated[str, Field(pattern=r"^[a-zA-Z]{2,3}(-[A-Za-z0-9]{2,8})*$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Root(Strict):
    schema_version: Literal["1.0"]


class Business(Strict):
    brand_id: ID
    store_id: ID
    brand_name: ID
    business_name: ID
    business_category: ID
    gbp_location_id: ID | None = None
    location: Text | None = None
    industry: ID | None = None
    services: list[ID] = Field(max_length=20)
    business_description: Text | None = None
    brand_type: ID | None = None
    config_version: Annotated[str, Field(pattern="^[1-9][0-9]{0,12}$")]


class Review(Strict):
    business: Business
    review_id: ID
    review_text: Text
    star_rating: int | None = Field(None, ge=1, le=5)
    reviewer_name: ID | None = None
    review_date: str | None = None
    language_hint: Lang | None = None
    source: Literal["excel", "api", "gbp", "manual"]

    @field_validator("review_date")
    @classmethod
    def normalize(cls, v):
        if v is None:
            return v
        if re.fullmatch(r"\d{4}-\d\d-\d\d", v):
            return date.fromisoformat(v).isoformat()
        if not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,3})?(Z|[+-]\d\d:\d\d)", v
        ):
            raise ValueError("timestamp")
        return (
            datetime.fromisoformat(v)
            .astimezone(UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )

    def digest(self, t):
        return hash_json(
            dict(
                self.model_dump(exclude={"business"}),
                tenant_id=t,
                brand_id=self.business.brand_id,
                store_id=self.business.store_id,
            )
        )


def hash_json(data):
    return sha256(rfc8785.dumps(data)).hexdigest()


class Submit(Root):
    review: Review


class Revision(Submit):
    expected_revision: int = Field(ge=1)


class Node(Strict):
    id: ID
    label: ID
    category: ID
    parent_id: ID | None = None
    definition: Text
    aliases: list[ID] = Field(default_factory=list, max_length=10)


class Brand(Root):
    brand_name: ID
    config_version: Annotated[str, Field(pattern="^[1-9][0-9]{0,12}$")]
    supported_languages: list[Lang] = Field(min_length=1, max_length=10)
    attributes: list[Node] = Field(max_length=30)


class Store(Business, Root):
    pass


PACKS = {
    "restaurant|hotel|cafe|dining": "Food Quality,Taste,Staff Behaviour,Ambience,Cleanliness,Pricing,Delivery,Waiting Time,Hospitality,Portion Size,Service Quality",
    "hospital|healthcare|clinic": "Doctor Expertise,Staff Behaviour,Treatment Quality,Waiting Time,Cleanliness,Facilities,Billing,Appointment Management,Patient Care",
    "retail|shopping|shop": "Product Quality,Product Availability,Pricing,Staff Assistance,Billing Speed,Store Cleanliness,Offers,Customer Service,Return Policy",
    "bank|financial": "Staff Behaviour,Transaction Speed,Loan Processing,Customer Support,Transparency,Charges,Digital Banking,Issue Resolution",
    "automobile|service center|garage": "Service Quality,Technician Expertise,Delivery Punctuality,Repair Cost,Spare Parts Availability,Staff Behaviour,Vehicle Condition,Customer Support",
}


def slug(name):
    return re.sub(r"\W+", "_", name.lower()).strip("_") or hash_json(name)[:10]


def taxonomy(b: Business, custom: list[Node]) -> dict:
    labels = next(
        (
            v
            for value in [b.business_category, b.industry, b.brand_type]
            if value
            for k, v in PACKS.items()
            if re.search(k, value, re.IGNORECASE)
        ),
        "Service Quality,Staff Behaviour,Pricing",
    ).split(",")
    nodes = {}
    for label in labels + b.services:
        key = slug(label)
        nodes.setdefault(
            key,
            Node(
                id=key,
                label=label,
                category=b.business_category,
                parent_id="food_quality"
                if key == "taste" and "Food Quality" in labels
                else None,
                definition=f"{label} in {b.brand_type or b.business_category} operations"
                + (" including speed of service" if key == "service_quality" else ""),
            ),
        )
    if len({x.id for x in custom}) != len(custom):
        raise ValueError("duplicate")
    nodes.update({x.id: x for x in custom})
    aliases = {}
    for key, x in nodes.items():
        if key.startswith("new:"):
            raise ValueError("reserved")
        for alias in [key, x.label, *x.aliases]:
            if aliases.setdefault(slug(alias), key) != key:
                raise ValueError("ambiguous alias")
        seen = set()
        while x.parent_id:
            if x.id in seen or x.parent_id not in nodes:
                raise ValueError("parent")
            seen.add(x.id)
            x = nodes[x.parent_id]
    return {k: x.model_dump() for k, x in nodes.items()}


Sign = Literal["Positive", "Negative", "Mixed", "Neutral"]
Score = Annotated[float, Field(ge=0, le=1)] | None


class Judgment(Strict):
    sentiment: Sign
    confidence: Score
    quotes: list[Text] = Field(min_length=1, max_length=8)


class Finding(Judgment):
    id: ID
    mention: Literal["explicit", "implicit", "both"]
    feedback: Text
    importance: Literal["low", "medium", "high", "unknown"]
    rationale: Text
    improvement: Text | None


class Output(Judgment):
    language: Lang
    experience: Text
    intent: Text | None
    complaints: list[Text]
    explanation: Text
    flags: list[Text]
    aspects: list[Finding]


def mask(s: str):
    return re.sub(
        r"[\w.+-]+@[\w.-]+|\+?\d[\d ()-]{6,}\d|https?://\S+",
        lambda m: "█" * len(m[0]),
        s,
    )


def same_language(left: str, right: str) -> bool:
    return left.lower().split("-")[0] == right.lower().split("-")[0]


def separate_clauses(left, right):
    return any(
        a["end"] <= b["start"] or b["end"] <= a["start"] for a in left for b in right
    )


def validate(raw: str, r: Review, snap: dict) -> dict:
    out = Output.model_validate_json(raw)
    nodes = snap["nodes"]
    flags = out.flags.copy()

    def evidence(j):
        spans = []
        for q in j.quotes:
            start = mask(r.review_text).find(q)
            if start < 0 or "█" in q:
                raise ValueError("unsupported quote")
            if mask(r.review_text).count(q) > 1:
                flags.append("repeated quote · first occurrence")
            spans.append(dict(quote=q, start=start, end=start + len(q)))
        if j.sentiment == "Mixed" and len(set(j.quotes)) < 2:
            # Preserve both sides of a single, verbatim contrast without inventing evidence.
            q = j.quotes[0]
            contrast = re.search(r"\s+(?:but|yet|however|लेकिन|परंतु|ஆனால்)\s+", q, re.I)
            if not contrast:
                raise ValueError("mixed needs two clauses")
            spans = []
            for lo, hi in [(0, contrast.start()), (contrast.end(), len(q))]:
                if not q[lo:hi].strip():
                    raise ValueError("empty contrast")
                spans.append(dict(quote=q[lo:hi], start=start + lo, end=start + hi))
            flags.append("contrast split · verify both signs")
        if j.sentiment == "Mixed" and not separate_clauses(spans, spans):
            raise ValueError("mixed needs distinct evidence")
        if j.confidence is None:
            flags.append("confidence_unavailable")
        return spans

    def kind(j):
        return "unavailable" if j.confidence is None else "model_uncalibrated"

    attrs = {}
    aliases = {
        slug(a): k for k, n in nodes.items() for a in [k, n["label"], *n["aliases"]]
    }
    for a in out.aspects:
        key = aliases.get(slug(a.id.removeprefix("new:")), a.id)
        if key in attrs:
            prev = attrs[key]
            extra = evidence(a)
            if (
                {prev["sentiment"], a.sentiment} != {"Positive", "Negative"}
                or any(q in prev["evidence"] for q in extra)
                or not separate_clauses(prev["evidence"], extra)
            ):
                raise ValueError("duplicate")
            prev.update(
                sentiment="Mixed",
                sentiment_confidence=None,
                confidence_kind="unavailable",
                customer_feedback=prev["customer_feedback"] + " / " + a.feedback,
                rationale=prev["rationale"] + " / " + a.rationale,
                evidence=prev["evidence"] + extra,
                mention=prev["mention"] if prev["mention"] == a.mention else "both",
                recommended_improvement_area=prev["recommended_improvement_area"]
                or a.improvement,
            )
            flags.extend(["opposing mentions combined", "confidence_unavailable"])
            continue
        n = nodes.get(key)
        if not n:
            if not key.startswith("new:") or not key[4:].strip():
                raise ValueError("unknown")
            flags.append("provisional: " + key[4:])
            n = dict(label=key[4:], category="Provisional", parent_id=None)
        parent = n["parent_id"]
        attrs[key] = dict(
            attribute_id=key,
            attribute=n["label"],
            attribute_category=n["category"],
            parent_id=parent,
            parent_attribute=nodes[parent]["label"] if parent else None,
            mention=a.mention,
            sentiment=a.sentiment,
            sentiment_confidence=a.confidence,
            confidence_kind=kind(a),
            customer_feedback=a.feedback,
            evidence=evidence(a),
            importance=a.importance,
            rationale=a.rationale,
            recommended_improvement_area=a.improvement,
        )
    if r.star_rating and (
        (r.star_rating >= 4 and out.sentiment == "Negative")
        or (r.star_rating <= 2 and out.sentiment == "Positive")
    ):
        flags.append("star conflict")
    if not any(same_language(out.language, tag) for tag in snap["languages"]):
        flags.append("unsupported language")
    if (
        sum(bool(re.search(p, r.review_text)) for p in ["[A-Za-z]", "[ऀ-ॿ]", "[஀-௿]"])
        > 1
    ):
        flags.append("multiple scripts")
    if mask(r.review_text) != r.review_text:
        flags.append("private spans masked")

    def signs(sign):
        return [
            v["attribute"] for v in attrs.values() if v["sentiment"] in (sign, "Mixed")
        ]

    return dict(
        overall_sentiment=out.sentiment,
        overall_confidence=out.confidence,
        confidence_kind=kind(out),
        overall_evidence=evidence(out),
        customer_experience=out.experience,
        language=out.language,
        key_topics=[x["attribute"] for x in attrs.values()],
        positive_aspects=signs("Positive"),
        negative_aspects=signs("Negative"),
        customer_intent=out.intent,
        complaint_categories=out.complaints,
        ai_analysis=out.explanation,
        recommended_improvement_areas=[
            a.improvement for a in out.aspects if a.improvement
        ],
        attributes=list(attrs.values()),
        unmentioned_attribute_ids=sorted(nodes.keys() - attrs.keys()),
        uncertainty_reasons=sorted(set(flags)),
    )

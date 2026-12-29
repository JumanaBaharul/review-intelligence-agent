"""Public v1 response types. Local extensions retain the portable core."""

from typing import Literal, Self

from pydantic import Field, model_validator

from backend.domain import Business, Lang, Review, Root, Score, Sign, Strict

Kind = Literal["unavailable", "model_uncalibrated"]


class Evidence(Strict):
    quote: str = Field(min_length=1)
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class Aspect(Strict):
    attribute_id: str
    attribute: str
    attribute_category: str
    parent_id: str | None = None
    parent_attribute: str | None = None
    mention: Literal["explicit", "implicit", "both"]
    sentiment: Sign
    sentiment_confidence: Score
    confidence_kind: Kind
    customer_feedback: str
    evidence: list[Evidence] = Field(min_length=1)
    importance: Literal["low", "medium", "high", "unknown"]
    recommended_improvement_area: str | None = None
    rationale: str


class Provenance(Strict):
    model_id: str
    prompt_version: str
    config_version: str
    trace_id: str
    origin: str = "Unknown"


class Analysis(Root):
    analysis_id: str
    brand_id: str
    store_id: str
    source: Literal["manual", "excel", "gbp", "api"]
    review_id: str
    review_digest: str = Field(pattern="^[0-9a-f]{64}$")
    taxonomy_version: str
    language: Lang
    overall_sentiment: Sign
    overall_confidence: Score
    confidence_kind: Kind
    overall_evidence: list[Evidence] = Field(min_length=1)
    customer_experience: str
    key_topics: list[str]
    positive_aspects: list[str]
    negative_aspects: list[str]
    customer_intent: str | None = None
    complaint_categories: list[str]
    ai_analysis: str
    recommended_improvement_areas: list[str]
    attributes: list[Aspect]
    unmentioned_attribute_ids: list[str]
    uncertainty_reasons: list[str]
    processed_at: str
    provenance: Provenance
    review_ref: str | None = None
    revision: int | None = None
    business: Business | None = None
    review_date: str | None = None
    star_rating: int | None = None
    review_text: str | None = None

    @model_validator(mode="after")
    def coherent(self) -> Self:
        keys = {a.attribute_id for a in self.attributes}
        if len(keys) != len(self.attributes) or keys.intersection(
            self.unmentioned_attribute_ids
        ):
            raise ValueError("ambiguous aspect")
        for score, kind in [
            (self.overall_confidence, self.confidence_kind),
            *((a.sentiment_confidence, a.confidence_kind) for a in self.attributes),
        ]:
            if (score is None) != (kind == "unavailable"):
                raise ValueError("confidence mismatch")
        if self.review_text is not None:
            self.check_evidence(self.review_text)
        return self

    def check_evidence(self, text: str):
        for span in self.overall_evidence + [
            q for a in self.attributes for q in a.evidence
        ]:
            if span.end > len(text) or text[span.start : span.end] != span.quote:
                raise ValueError("invalid evidence")

    def check_review(self, r: Review, tenant: str):
        if (
            self.brand_id,
            self.store_id,
            self.source,
            self.review_id,
            self.review_digest,
        ) != (
            r.business.brand_id,
            r.business.store_id,
            r.source,
            r.review_id,
            r.digest(tenant),
        ):
            raise ValueError("ANALYSIS_MISMATCH")
        self.check_evidence(r.review_text)


class AnalysisPage(Root):
    items: list[Analysis]
    next_cursor: int | None


class Error(Strict):
    code: str
    message: str
    retryable: bool
    trace_id: str


class Row(Strict):
    row: int
    status: str
    result_id: str | None
    error: Error | None
    attempt: int
    next_attempt: str | None
    review_ref: str | None
    revision: int | None
    review_id: str | None = None


class Counts(Strict):
    total: int
    succeeded: int
    failed: int


class Job(Root):
    job_id: str
    trace_id: str
    status: Literal["queued", "running", "retry_wait", "succeeded", "partial", "failed"]
    counts: Counts
    rows: list[Row]
    created: str | None = None
    result_id: str | None = None
    next_cursor: int | None = None

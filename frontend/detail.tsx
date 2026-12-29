import { useState, useRef } from "react";
import {
  CirclePlus,
  CircleMinus,
  CircleEqual,
  ArrowLeftRight,
  Quote,
  Star,
} from "lucide-react";
import { type Analysis, type Sign } from "./api";
export function Tag({ sign }: { sign: Sign }) {
  const Icon = {
    Positive: CirclePlus,
    Negative: CircleMinus,
    Mixed: ArrowLeftRight,
    Neutral: CircleEqual,
  }[sign];
  return (
    <span className={"tag " + sign}>
      <Icon size={14} />
      {sign}
    </span>
  );
}
function confidence(n: number | null) {
  return n === null ? "Unavailable" : Math.round(n * 100) + "%";
}
export function Detail({ x }: { x: Analysis }) {
  const [id, select] = useState(""),
    quote = useRef<HTMLParagraphElement>(null);
  const a = x.attributes.find((a) => a.attribute_id === id);
  const spans = a?.evidence ?? x.overall_evidence,
    p = x.provenance;
  const chars = Array.from(x.review_text);
  const cuts = [
    ...new Set([0, ...spans.flatMap((s) => [s.start, s.end]), chars.length]),
  ].sort((a, b) => a - b);
  return (
    <article>
      <div className="row">
        <h2>{x.review_id}</h2>
        <Tag sign={x.overall_sentiment} />
      </div>
      <small className="line">
        <Star size={15} />
        {x.star_rating ?? "Unrated"} · {x.language} ·{" "}
        {(x.review_date ?? x.processed_at).slice(0, 10)} · {x.source} · Revision{" "}
        {x.revision}
      </small>
      <p
        className="quote"
        dir="auto"
        lang={x.language}
        tabIndex={-1}
        ref={quote}
      >
        <Quote size={19} />
        {cuts.slice(0, -1).map((start, i) => {
          const text = chars.slice(start, cuts[i + 1]).join("");
          return spans.some((s) => start >= s.start && start < s.end) ? (
            <mark key={start}>{text}</mark>
          ) : (
            text
          );
        })}
      </p>
      {x.uncertainty_reasons.length > 0 && (
        <p className="warn">
          Check interpretation · {x.uncertainty_reasons.join(" · ")}
        </p>
      )}
      <h3>Review summary</h3>
      <p>{x.customer_experience}</p>
      {x.customer_intent && (
        <p>
          <strong>Expectation</strong> · {x.customer_intent}
        </p>
      )}
      {x.complaint_categories.length > 0 && (
        <small>Complaints · {x.complaint_categories.join(", ")}</small>
      )}
      <details>
        <summary>
          Overall explanation · {confidence(x.overall_confidence)}
        </summary>
        {x.ai_analysis}
      </details>
      <hr />
      <div className="row">
        <h3>Attribute evidence ({x.attributes.length})</h3>
        {id && <button onClick={() => select("")}>Show overall</button>}
      </div>
      <small>Model estimate · uncalibrated</small>
      {x.attributes.map((y) => (
        <div className="aspect" key={y.attribute_id}>
          <button
            aria-expanded={a === y}
            onClick={() => {
              select(a === y ? "" : y.attribute_id);
              quote.current?.focus();
            }}
          >
            <div className="row">
              <strong>
                {y.parent_attribute && y.parent_attribute + " / "}
                {y.attribute}
              </strong>
              <Tag sign={y.sentiment} />
            </div>
            <span>{y.customer_feedback}</span>
            <small>
              {y.mention} · {confidence(y.sentiment_confidence)} ·{" "}
              {y.importance} importance
            </small>
          </button>
          {a === y && (
            <section>
              <small>
                {y.attribute_category} / {y.attribute_id}
              </small>
              <p>{y.rationale}</p>
              {y.recommended_improvement_area && (
                <p className="info">
                  <b>Suggested action</b>
                  <br />
                  {y.recommended_improvement_area}
                </p>
              )}
            </section>
          )}
        </div>
      ))}
      <details>
        <summary>Unmentioned ({x.unmentioned_attribute_ids.length})</summary>
        {x.unmentioned_attribute_ids.join(", ").replaceAll("_", " ")}
      </details>
      <footer>
        {p.origin} ·{" "}
        {p.model_id === "fixture"
          ? "Fixture replay"
          : "Model run · " + p.model_id}{" "}
        · Sandbox
        <br />
        {p.prompt_version} · Taxonomy {x.taxonomy_version} · Trace {p.trace_id}
      </footer>
    </article>
  );
}

import { reviewDate } from "./dates";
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
const languages = new Intl.DisplayNames(["en"], { type: "language" });
export function languageName(code: string) {
  try {
    return languages.of(code) ?? code;
  } catch {
    return code;
  }
}
export function Rating({ value }: { value: number | null }) {
  return value == null ? (
    <span>Unrated</span>
  ) : (
    <span className="rating" role="img" aria-label={value + " out of 5 stars"}>
      {value}
      <Star size={16} fill="#fbbf24" color="#b77905" aria-hidden="true" />
    </span>
  );
}
const explanations: Record<string, string> = {
  "same text on another review": "Another review contains the same text.",
};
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
function confidence(n: number) {
  return Math.round(n * 100) + "%";
}
export function Detail({ x }: { x: Analysis }) {
  const [id, select] = useState(""),
    quote = useRef<HTMLParagraphElement>(null);
  const a = x.attributes.find((a) => a.attribute_id === id);
  const notes = x.uncertainty_reasons.filter(
    (reason) =>
      reason !== "confidence_unavailable" &&
      reason !== "opposing mentions combined",
  );
  const spans = a?.evidence ?? x.overall_evidence;
  // New mixed findings use the provider's positive-then-negative quote order.
  // For older records only colour an unambiguous pair of opposing phrases.
  function phraseTone(
    sign: Sign,
    evidence: Analysis["overall_evidence"],
    index: number,
  ): Sign {
    if (sign !== "Mixed" || evidence.length !== 2) return sign;
    const cues = evidence.map(({ quote }) => {
      if (
        /\b(?:not|never|no|hardly|barely|isn't|wasn't|but|although|yet)\b/i.test(
          quote,
        )
      )
        return null;
      const positive =
        /\b(?:loved|enjoyed|excellent|wonderful|delicious|amazing|helpful|friendly)\b/i.test(
          quote,
        );
      const negative =
        /\b(?:awful|terrible|disappointing|filthy|rude|too (?:salty|slow|loud|expensive|cold|high))\b/i.test(
          quote,
        );
      return positive === negative ? null : positive ? "Positive" : "Negative";
    });
    if (cues[0] && cues[1] && cues[0] !== cues[1]) return cues[index]!;
    if (
      x.provenance.prompt_version === "lens-5" &&
      x.provenance.model_id !== "fixture" &&
      !cues[0] &&
      !cues[1]
    ) {
      return index === 0 ? "Positive" : "Negative";
    }
    return "Mixed";
  }
  const evidence = a ? [a] : x.attributes;
  function tone(start: number, end: number): Sign {
    const signs = new Set<Sign>();
    for (const item of evidence) {
      item.evidence.forEach((span, i) => {
        if (start >= span.start && end <= span.end)
          signs.add(phraseTone(item.sentiment, item.evidence, i));
      });
    }
    if (signs.size === 1) return [...signs][0];
    if (signs.size > 1) return "Mixed";
    return phraseTone(
      x.overall_sentiment,
      spans,
      spans.findIndex((q) => start >= q.start && end <= q.end),
    );
  }
  const chars = Array.from(x.review_text);
  const cuts = [
    ...new Set([
      0,
      ...[...spans, ...evidence.flatMap((item) => item.evidence)].flatMap(
        (s) => [s.start, s.end],
      ),
      chars.length,
    ]),
  ].sort((a, b) => a - b);
  const groups = new Map<string, typeof x.attributes>();
  for (const item of x.attributes) {
    const key = item.parent_attribute || item.attribute;
    const items = groups.get(key) ?? [];
    items.push(item);
    groups.set(key, items);
  }
  return (
    <article>
      <div className="row">
        <h2 className="line">
          Customer review{" "}
          {x.provenance.origin === "Synthetic" && (
            <span className="sample-label">Sample</span>
          )}
        </h2>
        <Tag sign={x.overall_sentiment} />
      </div>
      <small className="line">
        <Rating value={x.star_rating} /> · {languageName(x.language)} ·{" "}
        {reviewDate(x.review_date ?? x.processed_at)} ·{" "}
        <span className="review-ref">ID {x.review_id}</span>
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
            <mark key={start} className={tone(start, cuts[i + 1])}>
              {text}
            </mark>
          ) : (
            text
          );
        })}
      </p>
      {notes.length > 0 && (
        <p className="warn">
          {notes
            .map(
              (reason) => explanations[reason] ?? reason.replaceAll("_", " "),
            )
            .join(" ")}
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
          Overall sentiment explanation
          {x.overall_confidence != null &&
            " · " + confidence(x.overall_confidence) + " confidence"}
        </summary>
        {x.ai_analysis}
      </details>
      <hr />
      <div className="row">
        <h3>
          Attribute evidence ({x.attributes.length}){" "}
          <span
            className="confidence-help"
            tabIndex={0}
            aria-label="Confidence scores are AI estimates, not verified probabilities."
          >
            ⓘ
            <span role="tooltip">
              Confidence scores are AI estimates, not verified probabilities.
            </span>
          </span>
        </h3>
        {id && <button onClick={() => select("")}>Show overall</button>}
      </div>

      {Array.from(groups, ([name, items]) => {
        const grouped = items.length > 1;
        return (
          <section
            key={name}
            className={grouped ? "evidence-group" : undefined}
          >
            {grouped && <h4>{name}</h4>}
            {items.map((y) => (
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
                      {!grouped &&
                        y.parent_attribute &&
                        y.parent_attribute + " / "}
                      {grouped && !y.parent_attribute
                        ? "Overview"
                        : y.attribute}
                    </strong>
                    <Tag sign={y.sentiment} />
                  </div>
                  {grouped && !y.parent_attribute && a !== y ? (
                    <span className="overview-hint">View overall feedback</span>
                  ) : y.customer_feedback.includes(" / ") ? (
                    <span className="observations">
                      {y.customer_feedback.split(" / ").map((line, i) => (
                        <span key={i}>{line}</span>
                      ))}
                    </span>
                  ) : (
                    <span>{y.customer_feedback}</span>
                  )}
                  <small className="line">
                    <span>
                      {y.mention === "explicit"
                        ? "Directly mentioned"
                        : y.mention === "both"
                          ? "Direct and implied"
                          : "Implied"}
                    </span>
                    {y.sentiment_confidence != null && (
                      <span>
                        {confidence(y.sentiment_confidence)} confidence
                      </span>
                    )}
                    {y.importance !== "unknown" && (
                      <span className={"priority " + y.importance}>
                        {y.importance} priority
                      </span>
                    )}
                  </small>
                </button>
                {a === y && (
                  <section>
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
          </section>
        );
      })}
    </article>
  );
}
